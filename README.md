# Günlük Tarım-Gıda Panosu

Dünya Bankası "Pink Sheet" (aylık dolar/ton) fiyatlarını TCMB EVDS günlük kuruyla TL'ye çevirir; `docs/` klasörü statik sayfadır.

## Kurulum
1. EVDS'ye üye olun, profilinizden **API anahtarını** alın.
2. Bu klasörü bir GitHub deposuna yükleyin. Settings > Secrets and variables > Actions > yeni secret: `EVDS_API_KEY`.
3. Settings > Pages > Source: `main` dalı, `/docs` klasörü.
4. Actions sekmesinden "Veriyi güncelle" iş akışını elle bir kez çalıştırın. Sonra her gün 09:00'da (TSİ) kendiliğinden çalışır.

## Yerelde deneme
    pip install requests openpyxl
    EVDS_API_KEY=anahtar python fetch_data.py
    cd docs && python -m http.server 8000   # http://localhost:8000

`docs/data.json` ilk kurulumda **örnek veridir** (`"demo": true`); betik ilk çalışınca gerçek veriyle değiştirir.

## Yayın öncesi
- Gelir modeli (reklam/abonelik) eklemeden önce TCMB ve Dünya Bankası şartlarını yeniden kontrol edin; TCMB site şartları ticari kullanım için yazılı izin istiyor.
- Sayfadaki kaynak/lisans ve "resmî görüş değildir" notlarını kaldırmayın.
