# Adaptif Trafik Sinyal Kontrol Sistemi Projesi
Proje raporu bağlantısı: [Google Drive](https://drive.google.com/file/d/13O4_MB9v27Ayk_Mmpor0hZgt-M4-KSss/view?usp=sharing)

## Projenin Amacı
Bu proje, trafik simülasyonundan veri alınarak büyük veri işleme araçları ile adaptif sinyal planı oluşturarak kavşaklardaki trafik yoğunluğunu azaltmayı hedefler.

## Projenin Akış Diyagramı
## Sistem Mimarisi

```mermaid
%%{init: {"theme": "base", "themeVariables": {"edgeLabelBackground": "#FFFFFF"}, "flowchart": {"curve": "linear"}}}%%
flowchart TB
    OSM["<b>OpenStreetMap</b><br/>Geofabrik Türkiye verisi"]

    subgraph DOCKER["Docker Compose Orkestrasyonu"]
        subgraph SIM["sumo-sim"]
            SUMO["<b>SUMO / TraCI</b><br/>trafik simülasyonu<br/>ve sinyal kontrolü"]
            PRODUCER["<b>Python Kafka Producer</b><br/>JSON telemetri"]
        end

        subgraph KAFKA["Apache Kafka (KRaft modu)"]
            RAW(["traffic.raw"])
            INIT["kafka-init<br/>topic'leri oluşturur"]
            METRICS(["traffic.metrics<br/>pencere özetleri"])
        end

        SPARK["<b>Spark Structured Streaming</b><br/>pencereli özetleme<br/>spark-processor"]
        KARAR["<b>Eşik Tabanlı Adaptif<br/>Karar Servisi</b><br/>eşik aşımında faz kısalır"]
        CLICKHOUSE[("<b>ClickHouse</b><br/>traffic_metrics<br/>control_decisions")]
        GRAFANA["<b>Grafana</b><br/>canlı izleme panosu"]
    end

    OSM -.->|"osmconvert, osmfilter ve duarouter<br/>ile çevrimdışı hazırlık"| SUMO
    SUMO --> PRODUCER
    PRODUCER --> RAW
    RAW --> SPARK
    SPARK ==> METRICS
    METRICS ==> KARAR
    KARAR ==>|"TraCI komutu:<br/>yeni faz süresi"| SUMO
    SPARK -->|"HTTP ile yazma"| CLICKHOUSE
    CLICKHOUSE --> GRAFANA

    classDef servis fill:#FFFFFF,stroke:#1F3A5F,stroke-width:2px,color:#1F3A5F
    classDef harici fill:#FFFFFF,stroke:#7F8C9B,stroke-width:2px,color:#1F3A5F
    classDef topicRaw fill:#DCE9F7,stroke:#7FA6D6,stroke-width:2px,color:#1F3A5F
    classDef topicMetrics fill:#FDEDE1,stroke:#E8A070,stroke-width:2px,color:#1F3A5F
    classDef kararServisi fill:#FDEDE1,stroke:#C2410C,stroke-width:2px,color:#1F3A5F
    classDef metin fill:none,stroke:none,color:#4B5563

    class SUMO,PRODUCER,SPARK,CLICKHOUSE,GRAFANA servis
    class OSM harici
    class RAW topicRaw
    class METRICS topicMetrics
    class KARAR kararServisi
    class INIT metin

    style DOCKER fill:#F4F8FD,stroke:#1F3A5F,stroke-width:2px,stroke-dasharray:6 4,color:#1F3A5F
    style SIM fill:#E6EEF8,stroke:#A9C4E4,stroke-width:2px,color:#1F3A5F
    style KAFKA fill:#FFFFFF,stroke:#1F3A5F,stroke-width:2px,color:#1F3A5F

    linkStyle default stroke:#1F3A5F,stroke-width:2px
    linkStyle 4,5,6 stroke:#C2410C,stroke-width:3px
    linkStyle 0 stroke:#7F8C9B,stroke-width:2px
```

| Ok | Anlamı |
|---|---|
| Lacivert, düz | Veri akışı |
| Turuncu, kalın | Kapalı çevrim geri besleme |
| Gri, kesikli | Çevrimdışı veri hazırlığı |

## Çalıştırma Adımları
Kod deposu `git clone` ile bir klasöre kopyalandıktan sonra `docker compose up -d` komutunu çalıştırmak yeterlidir. Simülasyonu kontrol eden `main.py` dosyasının ortam değişkenleri `Dockerfile` içerisinde düzenlenip `docker build -t edirne-trafik-sumo-sim:latest .` komutu ile tekrar derlenebilir. Grafana web görselleştirme `http://localhost:3000/d/edirne-traffic/edirne-kavsak-izleme` bağlantısında bulunabilir.

## Senaryo Oluşturma
Senaryolar, `scenario_N.rou.xml` isimli SUMO rota dosyaları şeklinde tutulmaktadır. Senaryo oluşturmaya yardımcı olacak fonksiyonlar `generate.py` içinde bulunabilir. Oluşturulan senaryoların araç ayrılma süreleri otomatik olarak SUMO araçlarından `sort_routes.py` ile sıraya konulmaktadır.
