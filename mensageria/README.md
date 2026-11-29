# Mensageria: fila de guias de transporte do Rota Vital

Atividade individual 2 (Mensageria) · Infraestrutura de Software · ADS · CESAR School · 2026.2
Aluno: Eduardo de Souza Cavalcanti Junior

Comunicação assíncrona com uma fila compatível com o Amazon SQS. Um **produtor** publica pedidos de guia de transporte, e **consumidores** retiram, processam e confirmam cada mensagem.

Com o exercício observei quatro comportamentos da fila:
- a mensagem só sai da fila quando o consumidor confirma (apaga);
- dois consumidores dividem o trabalho;
- a fila padrão entrega **pelo menos uma vez**;
- uma mensagem que falha volta depois do **visibility timeout**.

Também configurei uma **DLQ** (opcional).

## Vídeo

Demonstração (até 3 minutos): [youtu.be/Hm4iUrrs3J0](https://youtu.be/Hm4iUrrs3J0). Mostra a fila no ar, os dois consumidores dividindo as mensagens, a mensagem inválida voltando após o visibility timeout e a DLQ.

## Caminho escolhido

**Caminho A: ElasticMQ local**, com Docker Desktop no Windows 11 e comandos rodados no Git Bash. Não usei conta na AWS.

O ElasticMQ implementa a mesma API do SQS. O código só aponta para `http://localhost:9324`: para usar o SQS de verdade, bastaria tirar `endpoint_url` e as chaves falsas.

| Ferramenta | Versão |
|---|---|
| Docker | 29.8.2 |
| ElasticMQ | `softwaremill/elasticmq-native` (imagem Docker) |
| AWS CLI | v2 |
| Python | 3.14 + boto3 |

## Estrutura

```
mensageria/
├── produtor.py          # publica 20 pedidos válidos (R-001 a R-020) e 1 inválido
├── consumidor.py        # recebe, gera a guia e SÓ ENTÃO apaga a mensagem
├── criar_fila_dlq.py    # opcional: fila guias-com-dlq + DLQ guias-mortas (maxReceiveCount = 3)
├── requirements.txt     # boto3
└── evidencias/          # prints dos comandos e das saídas
```

## Como rodar

Pré-requisitos: Docker aberto, AWS CLI v2, Python 3.12 ou mais novo e `pip install -r requirements.txt`. No Windows, use o Git Bash.

Em cada terminal novo, entre na pasta e exporte as credenciais falsas: o ElasticMQ aceita qualquer valor, mas a AWS CLI exige que existam.

```bash
cd mensageria
export AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x AWS_DEFAULT_REGION=us-east-1
```

### 1. Subir a fila

```bash
# Terminal 1: deixar rodando
docker run --rm -p 9324:9324 softwaremill/elasticmq-native
```

```bash
# Terminal 2: criação da fila
aws sqs create-queue --queue-name guias --attributes VisibilityTimeout=15 \
    --endpoint-url http://localhost:9324

# Conferir o visibility timeout
aws sqs get-queue-attributes --queue-url http://localhost:9324/000000000000/guias \
    --attribute-names VisibilityTimeout --endpoint-url http://localhost:9324
```

### 2. Um consumidor

```bash
python consumidor.py          # terminal 2
python produtor.py            # terminal 3
```

O consumidor gera as 20 guias (`guia G-R-001 H-Recife` …). A mensagem inválida falha e volta a cada 15 segundos, com `ApproximateReceiveCount` aumentando (1, 2, 3…).

### 3. Dois consumidores

Pare o consumidor (Ctrl+C) e esvazie a fila, para a mensagem inválida da rodada anterior não se misturar:

```bash
aws sqs purge-queue --queue-url http://localhost:9324/000000000000/guias --endpoint-url http://localhost:9324
```

Depois abra dois terminais com o consumidor (cada um mostra o seu PID) e rode o produtor de novo:

```bash
python consumidor.py          # terminal 2
python consumidor.py          # terminal 3
python produtor.py            # terminal 4
```

### 4. Opcional: DLQ

```bash
python criar_fila_dlq.py                       # cria guias-mortas e guias-com-dlq (maxReceiveCount = 3)
FILA=guias-com-dlq python consumidor.py        # terminal 2
FILA=guias-com-dlq python produtor.py          # terminal 3

# Depois da 3ª falha, a mensagem inválida sai da fila principal e aparece na DLQ:
aws sqs receive-message --queue-url http://localhost:9324/000000000000/guias-mortas \
    --message-system-attribute-names ApproximateReceiveCount --endpoint-url http://localhost:9324
```

## Resultados

Rodado em 28/11/2026 no meu notebook (Windows 11, Docker Desktop, Git Bash). Os prints estão em [`evidencias/`](evidencias/).

| Print | O que mostra |
|---|---|
| [`01-elasticmq.png`](evidencias/01-elasticmq.png) | `docker ps` com o container `softwaremill/elasticmq-native` no ar na porta 9324 |
| [`02-create-queue.png`](evidencias/02-create-queue.png) | Fila `guias` criada, com `VisibilityTimeout` = 15 |
| [`03-um-consumidor.png`](evidencias/03-um-consumidor.png) | Um consumidor gera as 20 guias, e a mensagem inválida volta a cada 15 s |
| [`04-dois-consumidores.png`](evidencias/04-dois-consumidores.png) | Dois consumidores dividem as mensagens |
| [`05-dlq.png`](evidencias/05-dlq.png) | Depois de 3 falhas, a mensagem inválida vai para a DLQ `guias-mortas` |

**Um consumidor (PID 13744).** As 20 guias (G-R-001 a G-R-020) saíram em cerca de 1 segundo, logo depois do produtor publicar. A mensagem inválida falhou e, sem o `delete_message`, voltou exatamente a cada 15 segundos: 17:32:27, 17:32:42, 17:32:57, 17:33:12 e 17:33:27. O `ApproximateReceiveCount` subiu de 1 a 5.

**Dois consumidores.** As mensagens se dividiram meio a meio:
- PID 3112 pegou as pares (R-002, R-004 … R-020), 10 guias;
- PID 3420 pegou as ímpares (R-001, R-003 … R-019), 10 guias.

Os dois processaram ao mesmo tempo (17:35:28 e 17:35:29), então a ordem global de R-001 a R-020 não foi mantida: cada consumidor viu só uma parte das mensagens. A mensagem inválida também alternou entre eles: as tentativas 1, 2 e 4 caíram no PID 3420, e as tentativas 3 e 5 no PID 3112.

**DLQ.** A fila `guias-com-dlq` foi criada com `RedrivePolicy` apontando para `guias-mortas` e `maxReceiveCount` = 3. A mensagem inválida falhou 3 vezes (17:38:16, 17:38:31, 17:38:46) e não voltou mais para o consumidor. O `receive-message` na `guias-mortas` mostrou a mensagem `{"hospital": "H-Recife"}` com `ApproximateReceiveCount` = 4.

## Respostas

**1. Por que o consumidor só apaga a mensagem depois de processar? O que aconteceria se apagasse antes?**

Porque apagar é o jeito de o consumidor avisar a fila que terminou o trabalho. Enquanto ele processa, a mensagem só fica escondida dos outros, e não apagada. Se o consumidor cair ou der erro no meio, ela volta para a fila e alguém tenta de novo. Se apagasse antes de processar e desse erro depois, a mensagem sumiria sem a guia ter sido gerada, e o pedido do hospital se perderia sem ninguém ficar sabendo. A mensagem inválida mostra isso na prática: como o processamento falhou, ela não foi apagada e continuou voltando.

**2. Com dois consumidores, como as mensagens se dividiram? A ordem foi mantida? O que a documentação do SQS diz sobre ordem nas filas padrão?**

Dividiram quase igual: um consumidor pegou as 10 pares e o outro as 10 ímpares, e os dois trabalharam ao mesmo tempo. A ordem de R-001 a R-020 não foi mantida no geral, porque cada um processou a sua parte em paralelo. Por exemplo, R-002 e R-001 saíram no mesmo segundo, em processos diferentes. A [documentação do SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/standard-queues.html) diz que a fila padrão faz *best-effort ordering*: ela tenta manter a ordem, mas não garante, e as mensagens podem chegar fora da ordem de envio. Quem precisa de ordem garantida tem que usar uma fila FIFO.

**3. A fila padrão garante entrega pelo menos uma vez, e a mesma mensagem pode chegar duas vezes. O que isso exige do consumidor? Como vocês o tornariam idempotente?**

O consumidor tem que aguentar receber a mesma mensagem mais de uma vez sem gerar efeito duplicado. No caso do Rota Vital, não pode gerar duas guias para a mesma requisição. Para isso eu usaria o `requisicaoId` como chave: antes de gerar a guia, o consumidor confere se a guia G-<requisicaoId> já existe, por exemplo numa tabela com chave única no banco. Se já existir, ele não gera de novo e só apaga a mensagem. Assim, processar uma vez ou duas dá o mesmo resultado.

**4. Expliquem o visibility timeout com o que viram na mensagem inválida. Para que serve uma DLQ?**

O visibility timeout é o tempo em que a mensagem fica invisível depois que um consumidor a recebe; na fila `guias` são 15 segundos. A mensagem inválida foi recebida, deu erro e não foi apagada. Passados os 15 segundos, ela ficou visível de novo e foi entregue outra vez, com o `ApproximateReceiveCount` subindo (1, 2, 3, 4, 5). Com dois consumidores, ela ia para um ou para o outro em cada tentativa. Sem DLQ, ela ficaria voltando para sempre, gastando processamento. A DLQ (fila de mensagens mortas) recebe a mensagem depois de um número máximo de tentativas, 3 na minha `guias-com-dlq`. Assim ela sai do caminho dos pedidos válidos e fica guardada para alguém investigar o problema.

**5. No Rota Vital, qual a diferença entre o hospital chamar a emissão de guia diretamente (síncrono) e passar por uma fila (assíncrono)? O que se ganha e o que se perde?**

No síncrono, o hospital chama o serviço de guias e espera a resposta na hora. Se o serviço estiver lento ou fora do ar, o pedido do hospital trava ou dá erro. Com a fila, o hospital só publica o pedido e segue; a guia é gerada quando um consumidor estiver livre.

- **O que se ganha:** o serviço de guias pode cair sem perder pedidos, porque eles esperam na fila. Num pico de requisições, os pedidos ficam na fila em vez de derrubar o sistema. E dá para colocar mais consumidores para dividir o trabalho, como eu fiz com dois.
- **O que se perde:** a resposta imediata, porque o hospital não recebe a guia na mesma hora e precisa ser avisado depois ou consultar o status. A ordem dos pedidos deixa de ser garantida. E surgem cuidados novos: mensagens duplicadas (idempotência), mensagens que sempre falham (DLQ) e mais uma peça de infraestrutura para manter e monitorar.

## Uso de IA

| Ferramenta | Finalidade | Como validei |
|---|---|---|
| Claude (Anthropic) | Entender o funcionamento da fila (visibility timeout, entrega pelo menos uma vez, DLQ); adaptar os scripts do enunciado (horário nas linhas e variável `FILA`); escrever o `criar_fila_dlq.py`; revisar o README e as respostas | Rodei todos os passos no meu computador com o ElasticMQ e conferi cada saída nos prints. As respostas foram revisadas por mim e comparadas com o que observei e com a documentação do SQS sobre visibility timeout, filas padrão e DLQ. |

Uso permitido com declaração (PO-CESAR-021). Sei explicar o código e o comportamento observado.
