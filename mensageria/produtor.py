"""Produtor da fila de guias (Atividade individual 2: Mensageria).

Publica 20 pedidos válidos (R-001 a R-020) e um inválido, sem requisicaoId.

Uso:
    python produtor.py
    FILA=guias-com-dlq python produtor.py   # fila com DLQ (opcional)
"""
import json
import os

import boto3

FILA = os.environ.get("FILA", "guias")

sqs = boto3.client(
    "sqs", endpoint_url="http://localhost:9324", region_name="us-east-1",
    aws_access_key_id="x", aws_secret_access_key="x")
url = sqs.get_queue_url(QueueName=FILA)["QueueUrl"]

for i in range(1, 21):
    pedido = {"requisicaoId": f"R-{i:03d}", "hospital": "H-Recife"}
    sqs.send_message(QueueUrl=url, MessageBody=json.dumps(pedido))
sqs.send_message(QueueUrl=url, MessageBody=json.dumps({"hospital": "H-Recife"}))
print("21 mensagens enviadas para a fila", FILA)
