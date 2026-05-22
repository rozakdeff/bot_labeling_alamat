# Bot Labeling Alamat

Skrip Python untuk membaca `pelanggan.csv`, memperkaya alamat dengan Nominatim/geopy, lalu memberi label cabang melalui Ollama lokal.

## Format Input

CSV wajib memiliki kolom:

- `nama`
- `alamat`
- `link_maps`

Kolom lain akan tetap dipertahankan.

## Privasi Data

- Jangan commit file pelanggan atau hasil output ke repo publik.
- Secara default repo ini meng-ignore `pelanggan.csv` dan `pelanggan_terlabeli.csv` lewat `.gitignore`.

## Instalasi

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Pastikan Ollama berjalan di `http://localhost:11434`, misalnya dengan model:

```bash
ollama pull qwen2.5:1.5b
```

## Menjalankan

```bash
python label_alamat.py --input pelanggan.csv --output pelanggan_terlabeli.csv --model qwen2.5:1.5b
```

Output akan menambahkan kolom `branch_label` berisi `SEMARANG`, `SOLO`, atau `TIDAK DIKETAHUI`.
