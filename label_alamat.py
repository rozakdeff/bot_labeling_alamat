import argparse
import re
import time
from typing import Optional, Tuple
from urllib.parse import unquote

import pandas as pd
import requests
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderServiceError, GeocoderTimedOut, GeocoderUnavailable


OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "qwen2.5:1.5b"
USER_AGENT = "bot-labeling-alamat/1.0"
VALID_LABELS = {"SEMARANG", "SOLO", "TIDAK DIKETAHUI"}


geolocator = Nominatim(user_agent=USER_AGENT, timeout=10)
last_geocode_at = 0.0


def tunggu_rate_limit_geocoding() -> None:
    global last_geocode_at

    elapsed = time.monotonic() - last_geocode_at
    if elapsed < 1:
        time.sleep(1 - elapsed)

    last_geocode_at = time.monotonic()


def extract_coordinates_from_text(text: str) -> Optional[Tuple[float, float]]:
    if not text:
        return None

    decoded = unquote(str(text))
    patterns = [
        r"@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
        r"[?&]q=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
        r"[?&]ll=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
        r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)",
        r"\b(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, decoded)
        if not match:
            continue

        lat = float(match.group(1))
        lon = float(match.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon

    return None


def resolve_short_link(link: str) -> str:
    try:
        response = requests.get(
            link,
            allow_redirects=True,
            timeout=15,
            headers={"User-Agent": USER_AGENT},
        )
        return response.url or link
    except requests.RequestException as exc:
        print(f"[WARN] Gagal resolve link maps: {exc}")
        return link


def dapatkan_alamat_lengkap_dari_maps(link: str) -> Optional[str]:
    if pd.isna(link) or not str(link).strip():
        return None

    try:
        link_text = str(link).strip()
        coordinates = extract_coordinates_from_text(link_text)

        if coordinates is None and link_text.startswith(("http://", "https://")):
            resolved_link = resolve_short_link(link_text)
            coordinates = extract_coordinates_from_text(resolved_link)

        if coordinates is None:
            return None

        tunggu_rate_limit_geocoding()
        location = geolocator.reverse(coordinates, language="id", exactly_one=True)
        if location and location.address:
            return location.address
    except (GeocoderTimedOut, GeocoderUnavailable, GeocoderServiceError) as exc:
        print(f"[WARN] Reverse geocoding gagal: {exc}")
    except Exception as exc:
        print(f"[WARN] Error tidak terduga saat reverse geocoding: {exc}")

    return None


def cari_perumahan_ke_internet(alamat_pendek: str) -> Optional[str]:
    if pd.isna(alamat_pendek) or not str(alamat_pendek).strip():
        return None

    try:
        query = f"{str(alamat_pendek).strip()}, Jawa Tengah"
        tunggu_rate_limit_geocoding()
        location = geolocator.geocode(query, language="id", exactly_one=True)
        if location and location.address:
            return location.address
    except (GeocoderTimedOut, GeocoderUnavailable, GeocoderServiceError) as exc:
        print(f"[WARN] Text-search geocoding gagal: {exc}")
    except Exception as exc:
        print(f"[WARN] Error tidak terduga saat text-search geocoding: {exc}")

    return None


def bersihkan_output_label(raw_output: str) -> str:
    if not raw_output:
        return "TIDAK DIKETAHUI"

    cleaned = re.sub(r"<think>.*?</think>", "", raw_output, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<think>.*", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    cleaned = cleaned.upper()

    matches = re.findall(r"\b(SEMARANG|SOLO|TIDAK DIKETAHUI)\b", cleaned)
    if matches:
        return matches[-1]

    return "TIDAK DIKETAHUI"


def label_dari_aturan_wilayah(alamat_matang: str) -> Optional[str]:
    if not alamat_matang:
        return None

    alamat_upper = alamat_matang.upper()

    solo_keywords = (
        "SURAKARTA",
        "SUKOHARJO",
        "KARANGANYAR",
        "BOYOLALI",
        "KLATEN",
        "KARTASURA",
    )
    semarang_keywords = (
        "KOTA SEMARANG",
        "KABUPATEN SEMARANG",
        "KAB SEMARANG",
    )

    if any(keyword in alamat_upper for keyword in semarang_keywords):
        return "SEMARANG"

    if any(keyword in alamat_upper for keyword in solo_keywords):
        return "SOLO"

    semarang_kecamatan = (
        "BANYUMANIK",
        "CANDISARI",
        "GAJAHMUNGKUR",
        "GAYAMSARI",
        "GENUK",
        "GUNUNGPATI",
        "MIJEN",
        "NGALIYAN",
        "PEDURUNGAN",
        "SEMARANG BARAT",
        "SEMARANG SELATAN",
        "SEMARANG TENGAH",
        "SEMARANG TIMUR",
        "SEMARANG UTARA",
        "TEMBALANG",
        "TUGU",
        "UNGARAN",
        "AMBARAWA",
        "BAWEN",
        "BERGAS",
        "GETASAN",
        "JAMBU",
        "KALIWUNGU",
        "PABELAN",
        "PRINGAPUS",
        "SUMOWONO",
        "SURUH",
        "TENGARAN",
    )

    if "JAWA TENGAH" in alamat_upper and any(
        keyword in alamat_upper for keyword in semarang_kecamatan
    ):
        return "SEMARANG"

    return None


def tanyakan_ke_ollama(alamat_matang: str, model: str = DEFAULT_MODEL) -> str:
    if not alamat_matang:
        return "TIDAK DIKETAHUI"

    label_aturan = label_dari_aturan_wilayah(alamat_matang)
    if label_aturan:
        return label_aturan

    system_prompt = (
        "Anda adalah classifier wilayah cabang. Jawab hanya satu kata dari pilihan: "
        "SEMARANG, SOLO, atau TIDAK DIKETAHUI.\n"
        "SOLO mencakup: Surakarta, Sukoharjo, Karanganyar, Boyolali, Klaten, Kartasura.\n"
        "SEMARANG mencakup: Kota Semarang dan Kabupaten Semarang.\n"
        "Jika alamat tidak jelas atau di luar wilayah tersebut, jawab TIDAK DIKETAHUI."
    )

    payload = {
        "model": model,
        "prompt": f"{system_prompt}\n\nAlamat:\n{alamat_matang}\n\nLabel:",
        "stream": False,
        "options": {"temperature": 0},
    }

    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        label = bersihkan_output_label(data.get("response", ""))
        return label if label in VALID_LABELS else "TIDAK DIKETAHUI"
    except requests.RequestException as exc:
        print(f"[WARN] Request ke Ollama gagal: {exc}")
    except ValueError as exc:
        print(f"[WARN] Response Ollama bukan JSON valid: {exc}")
    except Exception as exc:
        print(f"[WARN] Error tidak terduga saat meminta label Ollama: {exc}")

    return "TIDAK DIKETAHUI"


def proses_file(input_csv: str, output_csv: str, model: str) -> None:
    df = pd.read_csv(input_csv)

    required_columns = {"nama", "alamat", "link_maps"}
    missing_columns = required_columns.difference(df.columns)
    if missing_columns:
        raise ValueError(f"Kolom wajib tidak ditemukan: {', '.join(sorted(missing_columns))}")

    labels = []
    total_rows = len(df)

    for index, row in df.iterrows():
        print(f"[INFO] Memproses baris {index + 1}/{total_rows}: {row.get('nama', '')}")

        alamat_lengkap = dapatkan_alamat_lengkap_dari_maps(row.get("link_maps"))
        if not alamat_lengkap:
            alamat_lengkap = cari_perumahan_ke_internet(row.get("alamat"))

        label = tanyakan_ke_ollama(alamat_lengkap, model=model)
        labels.append(label)

        print(f"[INFO] Label: {label} | Alamat geocoding: {alamat_lengkap or '-'}")
        time.sleep(1)

    df["branch_label"] = labels
    df.to_csv(output_csv, index=False)
    print(f"[DONE] Hasil disimpan ke {output_csv}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI-powered customer address labeling bot.")
    parser.add_argument("--input", default="pelanggan.csv", help="Path file CSV input.")
    parser.add_argument("--output", default="pelanggan_terlabeli.csv", help="Path file CSV output.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Nama model Ollama.")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    proses_file(args.input, args.output, args.model)
