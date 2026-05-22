# Contributing

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running

```bash
python label_alamat.py --input pelanggan.csv --output pelanggan_terlabeli.csv
```

## Notes

- Please do not commit customer data (`pelanggan.csv`) or output files.
- Be mindful of Nominatim usage policy and keep rate limiting enabled.
