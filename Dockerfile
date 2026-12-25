FROM ghcr.io/eclipse-sumo/sumo:latest

WORKDIR /proje

COPY . /proje/

RUN pip install --no-cache-dir traci sumolib

RUN python main.py