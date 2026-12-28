# Adaptif Trafik Sinyal Kontrol Sistemi Projesi
Proje raporu bağlantısı: [Google Drive](https://drive.google.com/file/d/13O4_MB9v27Ayk_Mmpor0hZgt-M4-KSss/view?usp=sharing)

## Projenin Amacı
Bu proje, trafik simülasyonundan veri alınarak büyük veri işleme araçları ile adaptif sinyal planı oluşturarak kavşaklardaki trafik yoğunluğunu azaltmayı hedefler.

## Çalıştırma Adımları
Kod deposu `git clone` ile bir klasöre kopyalandıktan sonra `docker compose up -d` komutunu çalıştırmak yeterlidir. Simülasyonu kontrol eden `main.py` dosyasının ortam değişkenleri `Dockerfile` içerisinde düzenlenip `docker build -t edirne-trafik-sumo-sim:latest .` komutu ile tekrar derlenebilir. Grafana web görselleştirme `http://localhost:3000/d/edirne-traffic/edirne-kavsak-izleme` bağlantısında bulunabilir.

## Senaryo Oluşturma
Senaryolar, `scenario_N.rou.xml` isimli SUMO rota dosyaları şeklinde tutulmaktadır. Senaryo oluşturmaya yardımcı olacak fonksiyonlar `generate.py` içinde bulunabilir. Oluşturulan senaryoların araç ayrılma süreleri otomatik olarak SUMO araçlarından `sort_routes.py` ile sıraya konulmaktadır.
