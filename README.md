# Serverless: guia de transporte do Rota Vital

Atividade individual 1 (Serverless) · Infraestrutura de Software · ADS · CESAR School · 2026.2
Aluno: Eduardo de Souza Cavalcanti Junior

> A **Atividade individual 2 (Mensageria)** está na pasta [`mensageria/`](mensageria/README.md).

Função serverless que gera a **guia de transporte** de uma requisição de bolsas de sangue do Rota
Vital. A função é acionada de dois jeitos: por um **evento** no formato do API Gateway
(`sam local invoke`) e por **HTTP** (`POST /guias` com `sam local start-api`). Com ela observei o
cold start, o reaproveitamento do ambiente, a falta de estado garantido entre chamadas e o limite
de tempo de execução.

## Caminho escolhido

**Caminho A: AWS SAM CLI local**, com Docker Desktop no Windows 11 e comandos rodados no Git Bash.
Não usei conta na AWS.

| Ferramenta | Versão |
|---|---|
| AWS SAM CLI | 1.174.0 |
| Docker | 29.8.2 |
| Python | 3.12 (runtime da função, no container) |

## Estrutura

```
serverless-rotavital/
├── template.yaml          # função, API (POST /guias) e Timeout em Globals
├── hello_world/app.py     # handler: lê o body e devolve a guia
├── events/pedido.json     # evento API Gateway gerado com sam local generate-event
└── evidencias/            # prints dos comandos e das saídas
```

## Como rodar

Pré-requisitos: Docker aberto e AWS SAM CLI. O build roda num container com Python 3.12 (`--use-container`), então não é preciso ter o Python 3.12 instalado. No Windows, use o Git Bash.

```bash
# 1. Build (dentro do Docker, com Python 3.12)
sam build --use-container

# 2. Invocação com evento
sam local generate-event apigateway aws-proxy --method POST --path guias > events/pedido.json
# No Windows, o sam.cmd não aceita JSON com aspas no --body (erro "'C:\Program' não é reconhecido"),
# então o body do pedido é colocado no evento com Python:
python -c 'import json; p="events/pedido.json"; e=json.load(open(p, encoding="utf-8-sig")); e["body"]=json.dumps({"requisicaoId":"R-001","hospital":"H-Recife","bolsas":["O-NEG-0142"]}); json.dump(e, open(p, "w", encoding="utf-8"), indent=2)'
sam local invoke -e events/pedido.json

# 3. Gatilho HTTP (num terminal)
sam local start-api                         # ou: sam local start-api --warm-containers LAZY
# (em outro terminal)
curl -X POST http://127.0.0.1:3000/guias -H "Content-Type: application/json" \
    -d '{"requisicaoId":"R-002","hospital":"H-Caruaru"}'

# 4. Limite de tempo
curl -X POST http://127.0.0.1:3000/guias -H "Content-Type: application/json" \
    -d '{"requisicaoId":"R-003","demorar":true}'
```

Respostas da função:
- `201` com `{"guia": "G-<requisicaoId>", "hospital": ..., "bolsas": [...], "invocacaoNesteAmbiente": N}`;
- `400` com `{"erro": "requisicaoId obrigatório"}` quando o body não traz `requisicaoId`.

## Experimentos e resultados

### 1. Invocação com evento (`sam local invoke`, duas vezes)

| Invocação | Tempo total (`real`) | Init Duration | Duration | Billed Duration | `invocacaoNesteAmbiente` | Resposta |
|---|---|---|---|---|---|---|
| 1ª | 38,821 s | 0,09 ms | 202,08 ms | 203 ms | 1 | 201, `G-R-001` |
| 2ª | 8,505 s | 0,06 ms | 82,93 ms | 83 ms | 1 | 201, `G-R-001` |

O que a saída mostrou:
- Na 1ª invocação, o SAM avisou `Local image was not found` e passou um bom tempo em
  `Building image...`, montando a imagem do emulador do Lambda
  (`public.ecr.aws/lambda/python:3.12-rapid-x86_64`). Na 2ª apareceu `Local image is up-to-date`.
- Cada invocação rodou num container diferente (o `SAM_CONTAINER_ID` mudou), e as duas devolveram
  `invocacaoNesteAmbiente: 1`: o `sam local invoke` cria um ambiente novo a cada execução.
- O `Init Duration` ficou perto de zero nas duas. O emulador local não mede a fase de Init como a
  AWS mede, então o custo do cold start aparece no tempo total (`real`), e não nesse campo.

Evidências: `evidencias/05-invoke-1.png`, `evidencias/06-invoke-2.png`

### 2. Gatilho HTTP: estado com e sem reaproveitamento do ambiente

| Chamada | `start-api` (padrão) | `start-api --warm-containers LAZY` |
|---|---|---|
| 1ª | `invocacaoNesteAmbiente`: 1 · Init Duration 0,07 ms · Duration 84,31 ms | `invocacaoNesteAmbiente`: 1 · Duration 88,41 ms |
| 2ª | 2 · sem Init · Duration 1,46 ms | 2 · Duration 1,20 ms |
| 3ª | 3 · sem Init · Duration 3,51 ms | 3 · Duration 1,55 ms |

**O resultado sem `--warm-containers` foi diferente do que o enunciado esperava.** O esperado era
1, 1, 1 (um container novo por chamada), mas deu 1, 2, 3. O log do `sam local start-api` explica:
- ao subir, o SAM 1.174.0 já mostrou `Initializing the lambda functions containers` e criou **um
  container** (`SAM_CONTAINER_ID: a61fb1d1...`) antes da primeira chamada;
- em cada chamada apareceu `Lambda function 'HelloWorldFunction' is already running`, ou seja, as
  três rodaram no mesmo container;
- só a 1ª linha `REPORT` tem `Init Duration`. A 2ª e a 3ª não têm, porque foram warm starts, e o
  `Duration` caiu de 84 ms para 1 a 4 ms.

Nesta versão do SAM, então, o `start-api` já reaproveita o container por padrão, como se fosse o
modo EAGER. Com `--warm-containers LAZY` o contador também foi 1, 2, 3. A diferença é que, no LAZY,
o SAM sobe sem criar nenhum container (não aparece o `Initializing the lambda functions
containers`) e só cria o container na primeira chamada.

O que zera o contador é **recriar o ambiente**. Toda vez que o servidor foi parado e iniciado de
novo, o contador voltou para 1. E no `sam local invoke` (experimento 1), que cria um container por
execução, o contador foi 1 nas duas vezes.

Evidências: `evidencias/07a-http-sem-warm-curl.png`, `evidencias/07b-http-sem-warm-servidor.png`,
`evidencias/08a-http-com-warm-curl.png`, `evidencias/08b-http-com-warm-servidor-subindo.png`,
`evidencias/08c-http-com-warm-servidor.png`

### 3. Limite de tempo

| Timeout no template | Resposta do `demorar: true` | Mensagem no servidor |
|---|---|---|
| 3 s | HTTP 502 `{"message":"Internal server error"}` (3 tentativas) | `Function 'HelloWorldFunction' timed out after 3 seconds`, `Invoke failed ... error=errResetReceived`, `Duration: 3000.00 ms`, `Billed Duration: 3000 ms` e `Invalid lambda response received: Lambda response must be valid json` |
| 10 s | HTTP 201 `{"guia": "G-R-003", "hospital": null, "bolsas": [], "invocacaoNesteAmbiente": 1}` depois de ~5 s | `Duration: 5099.50 ms`, `Billed Duration: 5100 ms`, sem erro |

Com Timeout de 3 s, a plataforma interrompeu a função aos 3000 ms, antes de ela terminar o `sleep`
de 5 s. A função não devolveu nada, e o API Gateway local respondeu 502. A execução foi cobrada
pelos 3000 ms inteiros mesmo sem resultado.

Com `Timeout: 10` (mudado no `template.yaml`, seguido de `sam build`), os 5 s do `sleep` couberam no
limite e a função devolveu a guia normalmente. Os 5100 ms foram cobrados, o que mostra que tempo
parado esperando também custa.

**O timeout também zerou o estado.** Os três `demorar: true` e as três chamadas `R-002` seguintes
rodaram no mesmo container (`is already running`). Mesmo assim, depois dos timeouts o contador
voltou a contar de 1 (1, 2, 3), e não de 4. O `errResetReceived` mostra que, no timeout, o runtime
é reiniciado e a memória do processo é perdida. A 1ª chamada depois disso levou 88 ms, contra 1 a
2 ms das seguintes. Na AWS acontece o mesmo: depois de um timeout, o ambiente é reiniciado e a
próxima invocação passa pelo Init de novo.

Evidências: `evidencias/09a-timeout-erro-curl.png`, `evidencias/09b-timeout-erro-servidor.png`,
`evidencias/10a-timeout-ajustado-curl.png`, `evidencias/10b-timeout-ajustado-servidor.png`

## Respostas

### 1. Por que a primeira invocação demorou mais que a segunda? O que acontece na fase de Init?

Uma função serverless não fica ligada esperando pedidos. Quando chega uma chamada e não existe
nenhum ambiente pronto, a plataforma precisa criar um do zero. Essa preparação é a **fase de Init**:
o Lambda cria um ambiente isolado, carrega o código, inicia o runtime (aqui o Python 3.12) e roda
tudo o que está fora do handler, como os `import` e a variável global `contador = 0`. Só depois
disso entra a fase de **Invoke**, que roda o `lambda_handler`. A chamada que precisa passar pelo
Init é o **cold start**. Quando o ambiente já existe e é reaproveitado (**warm start**), o Init não
se repete e a resposta sai mais rápido.

No meu teste, a 1ª invocação levou **38,8 s** e a 2ª, **8,5 s**. A maior parte da diferença veio do
SAM local: na 1ª, ele avisou `Local image was not found` e montou a imagem do emulador do Lambda
(`Building image...`). Na 2ª, a imagem já existia (`Local image is up-to-date`). As duas
invocações ainda pagaram cold start: o `sam local invoke` cria um container novo a cada execução (o
`SAM_CONTAINER_ID` mudou e o contador foi 1 nas duas). O `Duration` também caiu, de 202 ms para
83 ms. O `Init Duration` ficou perto de zero nas duas porque o emulador local não mede o Init como
a AWS mede. O custo da inicialização aparece no tempo total.

Na nuvem é parecido, em escala menor: a primeira chamada a um ambiente novo é mais lenta porque
passa pelo Init, e as próximas, se caírem no mesmo ambiente, são rápidas. Isso apareceu no
`start-api`: só a 1ª chamada teve linha de `Init Duration` e levou 84 ms; as seguintes, no mesmo
container, levaram de 1 a 4 ms.

### 2. O que o campo `invocacaoNesteAmbiente` mostrou com e sem `--warm-containers`? O que isso diz sobre guardar estado numa variável global?

O enunciado esperava 1, 1, 1 sem `--warm-containers` e 1, 2, 3 com ele. No meu computador, com o
**SAM CLI 1.174.0**, deu **1, 2, 3 nos dois casos**. O log explica o motivo: nesta versão, o
`sam local start-api` sem opção já cria um container ao subir (`Initializing the lambda functions
containers`) e reaproveita esse container em todas as chamadas (`Lambda function
'HelloWorldFunction' is already running`). Ele se comporta como o modo EAGER. Com
`--warm-containers LAZY`, o container só foi criado na primeira chamada e depois reaproveitado, e o
contador também subiu: 1, 2, 3.

O contador **voltou para 1** em três situações, todas em que o ambiente foi recriado:
- no `sam local invoke`, que cria um container por execução (1 e 1);
- toda vez que parei e subi o servidor de novo;
- depois do erro de tempo limite, quando o runtime foi reiniciado (`errResetReceived`) e o
  contador recomeçou do 1 mesmo no mesmo container.

O que isso diz: **uma variável global só guarda valor enquanto o ambiente vive**, e quem decide
quanto ele vive é a plataforma, não o programador. O ambiente pode ser destruído por inatividade,
por erro, por timeout ou por uma atualização. Além disso, com várias chamadas ao mesmo tempo, o
Lambda cria vários ambientes em paralelo, cada um com o seu próprio contador. Então não dá para
usar variável global para guardar dado do negócio, como o número da guia ou quantas guias foram
emitidas. Isso precisa ir para um armazenamento externo (no Rota Vital, o banco Postgres). A
variável global serve como cache de coisas caras de criar, como uma conexão ou uma configuração:
se o ambiente for reaproveitado, ganha-se tempo; se não, cria-se de novo sem prejuízo.

### 3. O que aconteceu com `demorar = true`? Qual é o tempo máximo de uma execução no Lambda, e o que fazer com um trabalho mais longo?

Com `demorar = true`, a função dorme 5 segundos, mas o template limitava a execução a 3
(`Timeout: 3` em `Globals`). A plataforma **interrompeu a função aos 3000 ms**, antes de ela
terminar. O log mostrou `Function 'HelloWorldFunction' timed out after 3 seconds`, a função não
devolveu resposta e o API Gateway local respondeu **HTTP 502** (`Internal server error`). Mesmo
sem resultado, os 3000 ms foram cobrados (`Billed Duration: 3000 ms`). O timeout também reiniciou
o runtime e apagou o contador, como contei na resposta 2. Depois que mudei para `Timeout: 10` e
rodei `sam build` de novo, a mesma chamada levou **5099 ms** e voltou **201** com a guia `G-R-003`.

O padrão do Lambda é 3 segundos, e o **máximo é 900 segundos (15 minutos)**. Quando a função é
chamada por HTTP pelo API Gateway, o limite prático é menor ainda: o API Gateway espera a resposta
por 29 segundos por padrão.

Para um trabalho mais longo, as opções são:
- **dividir em etapas menores** e encadear as etapas com o AWS Step Functions;
- **processar de forma assíncrona**: a API recebe o pedido, responde na hora que ele foi aceito e
  coloca o trabalho numa fila (SQS), de onde outras funções processam aos poucos;
- **rodar em outro tipo de serviço**, sem esse limite: um container no ECS/Fargate, o AWS Batch ou
  um servidor comum.

### 4. Quanto custam 1 milhão de execuções com 128 MB e 100 ms (preços de us-east-1 da aula)?

| Parte | Conta | Valor |
|---|---|---|
| Requisições | 1.000.000 × US$ 0,20 / 1.000.000 | US$ 0,20 |
| Computação | 128 MB = 0,125 GB · 0,125 GB × 0,1 s = 0,0125 GB-s por execução · × 1.000.000 = 12.500 GB-s · × US$ 0,0000166667 | US$ 0,2083 |
| **Total** | | **≈ US$ 0,41** |

Um milhão de execuções desta função custaria cerca de **41 centavos de dólar**. O Lambda cobra duas
coisas: cada requisição e o tempo de execução multiplicado pela memória (GB-s). A AWS conta
1 GB = 1024 MB, por isso 128 MB são 0,125 GB. O tempo é cobrado em milissegundos e só enquanto a
função roda: se ninguém chamar, o custo é zero. Esse volume ainda cabe na faixa sempre gratuita (1
milhão de requisições e 400 mil GB-s por mês), então na prática sairia de graça.

O custo cresce na mesma proporção da memória e da duração. Se a função dormisse os 5 s do
`demorar` em todas as chamadas, seriam 0,125 GB × 5 s = 0,625 GB-s por execução, ou US$ 10,42 de
computação por milhão, 50 vezes mais. Ou seja, no serverless, esperar também custa.

### 5. Em que parte do Rota Vital uma função assim faria sentido, e em qual não faria?

O Rota Vital controla o estoque de bolsas de sangue dos bancos de sangue, recebe as requisições
dos hospitais, sugere o lote, monta a rota de distribuição e registra os descartes. O backend é
Spring Boot com JPA e banco Postgres.

**Faria sentido** em tarefas curtas, que não precisam guardar estado e que acontecem por evento ou
de vez em quando:
- **gerar a guia de transporte** (o exemplo desta atividade) quando uma requisição é aprovada:
  recebe os dados, monta a guia (ou um PDF) e termina em milissegundos;
- uma **tarefa agendada uma vez por dia** que procura bolsas perto do vencimento e avisa o banco de
  sangue. Ela roda poucos segundos por dia, então pagar só pela execução sai muito mais barato do
  que um servidor ligado o tempo todo;
- **notificações**, como avisar o hospital quando a entrega sai.

**Não faria sentido** no backend principal do sistema, a API que as telas usam o tempo todo:
- ele é Java/Spring Boot, que demora segundos para iniciar, e o cold start apareceria para o
  usuário;
- ele mantém um pool de conexões abertas com o banco. Com serverless, cada ambiente abriria as suas
  próprias conexões, e muitas chamadas ao mesmo tempo estourariam o limite de conexões do Postgres;
- com uso constante, um servidor sempre ligado sai mais simples e não fica mais caro.

Também não faria sentido em algo que precise guardar estado em memória ou ficar conectado (como
acompanhar a rota em tempo real), nem em processamento longo, como recalcular as rotas da rede
inteira, que esbarra no limite de 15 minutos.

## Evidências

| Arquivo | O que mostra |
|---|---|
| `01-versoes.png` | versões do SAM CLI e do Docker |
| `02-projeto.png` | projeto criado pelo `sam init` (Hello World, python3.12, zip): arquivos e `samconfig.toml` |
| `03-template.png` | template com `/guias`, `post` e `Timeout: 3` |
| `04-build.png` | `sam build` com sucesso |
| `05-invoke-1.png`, `06-invoke-2.png` | duas invocações com evento e os tempos |
| `07a-http-sem-warm-curl.png` | 3 chamadas curl com `sam local start-api` (padrão): 1, 2, 3 |
| `07b-http-sem-warm-servidor.png` | log do servidor: um container criado na subida, `is already running` em cada chamada |
| `08a-http-com-warm-curl.png` | 3 chamadas curl com `--warm-containers LAZY`: 1, 2, 3 |
| `08b-http-com-warm-servidor-subindo.png` | servidor LAZY subindo sem criar container |
| `08c-http-com-warm-servidor.png` | log do servidor LAZY: timeouts e as 3 chamadas seguintes |
| `09a-timeout-erro-curl.png` | `demorar: true` com Timeout de 3 s: HTTP 502 |
| `09b-timeout-erro-servidor.png` | `timed out after 3 seconds` no log do servidor |
| `10a-timeout-ajustado-curl.png` | Timeout de 10 s e a chamada `demorar: true` com 201 |
| `10b-timeout-ajustado-servidor.png` | log da chamada com Duration de ~5000 ms |

Vídeo (até 3 min): https://youtu.be/W-lviBN2phg

## Uso de IA

- **Finalidade:** montar o roteiro de comandos para o Windows/Git Bash (inclusive contornar o erro
  do `sam.cmd` com JSON no `--body`), interpretar os logs do SAM e **redigir este README, incluindo
  as respostas**, a partir dos resultados que eu obtive. O código da função é o do enunciado.
- **Como validei:** rodei todos os comandos no meu computador e conferi as saídas, que estão nos
  prints de `evidencias/` e no vídeo. Os tempos, os valores de `invocacaoNesteAmbiente` e as
  mensagens de erro citados no README são os que eu obtive.