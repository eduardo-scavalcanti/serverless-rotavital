"""Consumidor da fila de guias (Atividade individual 2: Mensageria).

Retira até 10 mensagens por vez (long polling de 10 s), gera a guia de transporte e só então
apaga a mensagem. Se o processamento falha, a mensagem NÃO é apagada: ela volta a ficar
visível depois do visibility timeout da fila e é entregue de novo.

Uso:
    python consumidor.py               # fila "guias"
    FILA=guias-com-dlq python consumidor.py   # fila com DLQ (opcional)
"""
import json
import os
from datetime import datetime

import boto3

FILA = os.environ.get("FILA", "guias")

# ElasticMQ local: aceita qualquer credencial. Para o Amazon SQS (Caminho B), basta tirar
# endpoint_url e as chaves e usar as credenciais do "aws configure".
sqs = boto3.client(
    "sqs", endpoint_url="http://localhost:9324", region_name="us-east-1",
    aws_access_key_id="x", aws_secret_access_key="x")
url = sqs.get_queue_url(QueueName=FILA)["QueueUrl"]


def agora():
    return datetime.now().strftime("%H:%M:%S")


def processar(pedido):
    if "requisicaoId" not in pedido:
        raise ValueError("mensagem sem requisicaoId")
    print(agora(), os.getpid(), "guia G-" + pedido["requisicaoId"], pedido.get("hospital"), flush=True)


print(agora(), os.getpid(), "consumindo a fila", FILA, flush=True)
while True:
    resp = sqs.receive_message(
        QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=10,
        MessageSystemAttributeNames=["ApproximateReceiveCount"])
    for m in resp.get("Messages", []):
        try:
            processar(json.loads(m["Body"]))
            # Só apaga depois de processar: se o consumidor cair antes desta linha,
            # a mensagem volta para a fila e outro consumidor a processa.
            sqs.delete_message(QueueUrl=url, ReceiptHandle=m["ReceiptHandle"])
        except Exception as e:
            print(agora(), os.getpid(), "falhou; volta para a fila:", e, m.get("Attributes"), flush=True)
