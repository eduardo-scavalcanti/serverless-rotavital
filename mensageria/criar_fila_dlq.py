"""Opcional: cria a fila "guias-com-dlq", ligada a uma fila de mensagens mortas.

Depois de 3 recebimentos sem confirmação (maxReceiveCount), a mensagem sai de
"guias-com-dlq" e vai para "guias-mortas", em vez de voltar para sempre.

Uso:
    python criar_fila_dlq.py
"""
import json

import boto3

sqs = boto3.client(
    "sqs", endpoint_url="http://localhost:9324", region_name="us-east-1",
    aws_access_key_id="x", aws_secret_access_key="x")

# 1. A fila de mensagens mortas é uma fila comum.
url_dlq = sqs.create_queue(QueueName="guias-mortas")["QueueUrl"]
arn_dlq = sqs.get_queue_attributes(QueueUrl=url_dlq, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]

# 2. A fila principal aponta para ela na RedrivePolicy.
politica = {"deadLetterTargetArn": arn_dlq, "maxReceiveCount": "3"}
url = sqs.create_queue(QueueName="guias-com-dlq", Attributes={
    "VisibilityTimeout": "15",
    "RedrivePolicy": json.dumps(politica),
})["QueueUrl"]

print("DLQ:", url_dlq, "(", arn_dlq, ")")
print("Fila:", url)
print("RedrivePolicy:", sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["RedrivePolicy"])["Attributes"]["RedrivePolicy"])
