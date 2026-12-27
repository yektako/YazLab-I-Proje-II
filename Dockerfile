# Dockerfile
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt update
RUN apt install -y --no-install-recommends libx11-6 libxext6 libxrender1 libxrandr2 libxi6 libxcursor1 libxinerama1 libgl1 libatomic1
RUN rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir eclipse-sumo traci sumolib kafka-python==2.3.0

WORKDIR /yazlab-proje
COPY . .

# SCENARIO=1, 2 veya 3 ise "-s" ile geçirilir; boş bırakılırsa senaryosuz çalışır
ENV SCENARIO=1

CMD ["sh", "-c", "exec python main.py ${SCENARIO:+-s $SCENARIO}"]
