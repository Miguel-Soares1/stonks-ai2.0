# Stonks AI Desktop

App nativo para Windows. Substituiu a antiga interface Streamlit, já removida.

```
StonksAI.exe
 └── janela nativa (pywebview → WebView2 do Windows)
       └── frontend/ (HTML + CSS + JS em módulos, sem etapa de build)
             └── API local FastAPI em 127.0.0.1, numa porta livre aleatória
                   └── agentes e banco que já existem em stonks_ai/
```

## Telas

| Área | Tela | O que faz |
|---|---|---|
| | Início | Saldo nas contas, quanto entrou e saiu, investimentos e patrimônio total (quando há carteira), o mês em uma frase, ritmo de gastos, insight do mês (calculado pelo código; a IA só explica se você pedir), saldo em 90 dias, receitas e despesas dos últimos 6 meses, recorrentes, metas, watchlist e resumo do mês pela IA |
| Mercado | Ativos | Cotação, histórico (1M a 5A), fundamentos com explicação de cada indicador e análise pela IA. Abre pela busca **Ctrl K** |
| | Watchlist | Ativos acompanhados, preço-alvo e distância até ele. Com o app aberto ou na bandeja, uma notificação do Windows avisa quando um ativo chega ao preço-alvo |
| | Comparar | De 2 a 5 ativos: desempenho em base 100, indicadores lado a lado e comparação pela IA |
| Minhas finanças | Transações | Filtros, adicionar, editar e excluir. **Exportar Excel** do ano (transações, resumo por mês, despesas por categoria). Importar extrato pelo botão ou **arrastando o arquivo para a janela**. Transações recorrentes (semanal, quinzenal, mensal, anual) são lançadas sozinhas quando a data chega |
| | Orçamento | Limite mensal por categoria e quanto já foi usado (substitui a aba Categorias). Regras de categoria aprendidas: ao corrigir a categoria de uma transação, o estabelecimento passa a ir sempre para ela |
| | Carteira | Posições (ações, FIIs, ETFs, BDRs e criptomoedas) com preço médio, cotação, resultado e peso; rentabilidade comparada com CDI e Ibovespa; proventos dos últimos 12 meses; histórico de operações. Importa os extratos de **Negociação** e **Movimentação** da Área do Investidor da B3 (pelo botão ou arrastando `negociacao-*.xlsx`/`movimentacao-*.xlsx` para a janela) e aceita operações lançadas à mão. **Relatório do IR** em Excel |
| | Contas | Contas e cartões com saldo |
| | Metas | Criar, editar, adicionar valor e acompanhar prazo |
| | Alertas | Avisos de orçamento e metas; verificar agora e dispensar |
| Assistente | Conversar com a IA | Chat com histórico; a resposta aparece enquanto é escrita. A IA **consulta o app** para responder: cotações e indicadores, quanto você gastou, contas, carteira, metas, orçamento e watchlist, além de uma calculadora; acima da resposta aparece o que ela consultou (ADR 026). Pedidos como "gastei 45 no iFood", "guardei 300 na meta da viagem" , "adiciona a WEGE3 na watchlist" ou "comprei 100 PETR4 a 38" (vai para a Carteira) viram um cartão com **Confirmar** e **Cancelar**: nada é gravado antes do clique (ADRs 027 e 028). A mesma conversa abre num painel flutuante pelo botão **Perguntar à IA**, sem sair da tela atual |
| | Ajustes | Modelo da IA local (lista os modelos do Ollama com o tamanho), bolsa padrão, PIN, backup, **segundo plano** (fechar a janela deixa o app na bandeja; abrir com o Windows) e informações do sistema |

Todas as respostas da IA chegam em **streaming**: o primeiro trecho aparece em menos de 1 segundo, em vez de esperar a resposta inteira.

## Bandeja e alertas de preço-alvo

Fechar a janela deixa o app rodando no ícone da bandeja (perto do relógio). De lá ele verifica os
preços-alvo da watchlist ao abrir e a cada 5 minutos no horário do pregão, e avisa com uma notificação
do Windows. Clique no ícone para abrir a janela; **Sair**, no menu do ícone, encerra de verdade.

- Abrir o atalho de novo com o app na bandeja só mostra a janela que já existe (uma instância por pasta de dados).
- **Abrir com o Windows** (Ajustes → Segundo plano) inicia o app escondido na bandeja. Só no app instalado:
  pelo código-fonte, o comando dependeria da pasta do projeto.
- Para fechar a janela e encerrar o app de uma vez, desmarque "Ao fechar a janela, continuar na bandeja" em Ajustes → Segundo plano.

## Rodar em modo desenvolvimento

```bash
pip install -e ".[desktop]"
python -m desktop.app
```

Para mexer só no visual, rode a API e abra no navegador (F5 recarrega):

```bash
uvicorn desktop.api:app --port 8765
# abra http://127.0.0.1:8765
```

Para testar sem tocar nos seus dados reais, aponte para outra pasta com `STONKS_DATA_DIR`.

## Gerar o executável

```bash
pyinstaller desktop/stonks-desktop.spec --noconfirm
```

O resultado fica em `dist/StonksAI/` (cerca de 260 MB).

Na primeira abertura, o app cria sozinho o banco, as categorias, as contas e os alertas padrão (o equivalente ao `stonks init`).

## Gerar o instalador

Com o [Inno Setup 6](https://jrsoftware.org/isinfo.php) instalado (`winget install JRSoftware.InnoSetup --scope user`):

```bash
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" desktop\installer\stonks-ai.iss
```

Gera `dist/installer/StonksAI-Setup-<versão>.exe`, em português:

- Instala só para o usuário atual, sem pedir administrador.
- Cria atalho no menu Iniciar e, se o usuário quiser, na área de trabalho.
- Aparece em "Aplicativos instalados" para desinstalar.
- Na desinstalação, **pergunta** se deve apagar também os dados financeiros. O padrão é manter.

Mantenha `AppVersion` do `.iss` igual à versão do `pyproject.toml` e a `__version__` de `stonks_ai/__init__.py`.

## Atualização automática

O app instalado se atualiza sozinho a partir dos **releases publicados** no GitHub (ADR 030):

1. Ao abrir, procura em segundo plano o último release de `Miguel-Soares1/stonks-ai2.0`. Se a versão for maior que a instalada, baixa o `StonksAI-Setup-<versão>.exe` para `%APPDATA%\StonksAI\atualizacoes` e confere o tamanho e o SHA-256 informados pela API do GitHub.
2. Aparece um aviso no topo: "A versão X foi baixada", com **Atualizar agora**.
3. Na próxima vez que o app for aberto (ou ao clicar em Atualizar agora), o instalador roda com `/SILENT /AUTOUPDATE` antes da janela: mostra só a barra de progresso e reabre o app já atualizado. Os dados em `%APPDATA%\StonksAI` não são tocados.

Abrindo com o Windows (`--tray`), o app não instala nada, só baixa. Dá para desligar em Ajustes → Atualizações. Rodando pelo código-fonte, a atualização fica desligada (use o git).

### Publicar uma versão

1. Suba a versão nos três lugares (`pyproject.toml`, `stonks_ai/__init__.py`, `AppVersion` do `.iss`).
2. Gere o executável e o instalador (seções acima).
3. Crie o release com a tag `v<versão>` e anexe `dist/installer/StonksAI-Setup-<versão>.exe` **com esse nome exato**:
   ```bash
   gh release create v0.3.0 dist/installer/StonksAI-Setup-0.3.0.exe --title "Stonks AI 0.3.0" --notes-file notas.md
   ```
   Rascunhos (`--draft`) e pré-lançamentos (`--prerelease`) não são oferecidos aos apps instalados; só o release publicado.

Quem tem uma versão sem a atualização automática (0.2.0 ou anterior) precisa instalar a 0.3.0 à mão uma vez.

## Segurança

| Proteção | Como funciona |
|---|---|
| Token por sessão | O app gera um token aleatório a cada abertura e o entrega só à janela. Chamadas à API sem ele recebem 401, então outros programas ou sites abertos no navegador não leem seus dados. |
| Só endereço local | A API escuta em `127.0.0.1` e recusa requisições com outro `Host` (bloqueia DNS rebinding). |
| Cabeçalhos | Content-Security-Policy restrita (só scripts do próprio app, nada externo), `nosniff`, sem `Referer`, sem cache. |
| Janela em modo privado | A WebView não grava cache, cookies nem histórico das páginas em disco. |
| Respostas da IA | O texto é escapado antes de virar HTML; uma resposta maliciosa não consegue injetar scripts. |
| Bloqueio por PIN | Opcional (Ajustes). Com PIN, a API responde 423 a qualquer rota de dados até o PIN ser digitado, e bloqueia de novo após um tempo sem uso (5 min a 1 h, ou só ao abrir). O PIN fica como hash scrypt com sal; erros seguidos (ao desbloquear ou ao trocar o PIN) aumentam a espera; trocar o PIN só com o app desbloqueado. Não criptografa o banco: protege o app aberto, não os arquivos. Esqueceu o PIN? Com o app fechado, apague `pin_hash` em `config.yaml`. |
| Windows Hello | Opcional, junto do PIN. O Windows confere a pessoa (rosto, digital ou PIN do Windows) e o app recebe só o resultado; nenhum dado biométrico passa por ele. Não abre o banco cifrado: para isso, só a senha do app. Ver ADR 031. |
| Senha do app | Opcional (Ajustes → Senha do app). Cifra o banco e os backups com SQLCipher (AES-256; chave derivada da senha pelo PBKDF2 do SQLCipher). A senha não é gravada: o app abre lacrado e pede a senha; até lá a API responde 423 e o banco nem é aberto. Trocar ou remover converte também os backups. **Senha esquecida não tem recuperação.** Ver ADR 029. |
| Atualização | O app só baixa instaladores de releases publicados do próprio repositório, por HTTPS e só de endereços do GitHub (conferidos antes de cada requisição, inclusive redirecionamentos); o tamanho e o SHA-256 têm de bater com os da API do GitHub, conferidos ao baixar e de novo antes de executar; nunca instala versão igual ou menor. O instalador não é assinado (certificado pago): a confiança está na conta do GitHub que publica. |
| Ocultar valores | O botão de olho no topo troca todos os valores pessoais por `R$ ••••`, inclusive nas respostas da IA. |
| IA só local | A IA roda no Ollama, no seu computador: perguntas, cotações e resumos do mês não saem dele. Não há chave de API para guardar (ADR 025). |
| Backup | Cópia automática semanal (guarda as 8 últimas) em `backups/` dentro da pasta de dados, mais backup manual e restauração em Ajustes. Restaurar salva antes uma cópia do estado atual. |
| Extrato fica local | A categorização roda no próprio app (regras aprendidas e palavras-chave). O botão "Organizar com IA" usa a IA local (Ollama); sem o Ollama aberto, ele avisa e não faz nada. |
| Importação | Só CSV, Excel e PDF, até 20 MB, processados numa pasta temporária apagada em seguida. |

Rodando a API à mão (`uvicorn desktop.api:app`), não há token: use só para desenvolvimento. Para testar com token, defina `STONKS_API_TOKEN` e abra `http://127.0.0.1:8765/?t=<token>`.

## Onde ficam os dados

| Modo | Pasta |
|---|---|
| Desenvolvimento | `data/` do projeto (como antes) |
| Executável | `%APPDATA%\StonksAI` |
| Qualquer modo | o que estiver em `STONKS_DATA_DIR`, se definido |

## Estrutura

```
desktop/
├── app.py            # abre a janela, sobe a API e verifica os preços-alvo
├── api.py            # FastAPI: rotas + inicialização + frontend estático
├── state.py          # agentes compartilhados (recriados ao trocar a IA)
├── streaming.py      # respostas da IA em streaming sem travar o servidor
├── tray.py           # ícone na bandeja e notificações
├── icon.py           # desenho da logo; gera assets/stonks.ico
├── single_instance.py, autostart.py, lock.py
├── assets/stonks.ico # ícone da janela, do executável e do instalador
├── installer/        # script do Inno Setup
├── routes/           # finance, market, portfolio, reports, assistant, settings
└── frontend/
    ├── index.html, styles.css
    └── js/
        ├── main.js   # rotas (#tela/parametro), tema, Ctrl K, arrastar extrato
        ├── core.js   # formatação pt-BR, API, diálogos, avisos, markdown
        ├── charts.js # gráficos SVG (linha e barras)
        └── views/    # uma tela por arquivo
```

## API

| Rota | O que faz |
|---|---|
| `GET /api/status` | IA disponível, modelo e pasta de dados |
| `GET /api/dashboard?year=&month=` | Resumo do mês, mês anterior, saldo de 90 dias, metas e alertas |
| `GET /api/dashboard/summary-ai?year=&month=` | Resumo do mês pela IA (streaming) |
| `GET /api/months?count=6` | Receitas e despesas dos últimos meses |
| `GET /api/asset/{ticker}?period=` | Cotação, fundamentos e histórico |
| `GET /api/asset/{ticker}/history?period=` | Só o histórico |
| `GET /api/asset/{ticker}/analysis` | Análise pela IA (streaming) |
| `GET/POST /api/watchlist`, `PATCH/DELETE /api/watchlist/{id}` | Watchlist |
| `GET /api/compare?tickers=&period=` | Comparação em base 100 |
| `GET /api/compare/analysis?tickers=` | Comparação pela IA (streaming) |
| `GET/POST /api/transactions`, `PUT/DELETE /api/transactions/{id}` | Transações |
| `POST /api/import?filename=` | Importar extrato (o corpo é o arquivo) |
| `GET /api/portfolio` | Posições com cotação, totais e proventos por mês |
| `GET /api/portfolio/performance` | Rentabilidade ponderada no tempo contra CDI e Ibovespa (série semanal e resumo por período) |
| `GET/POST /api/portfolio/operations`, `DELETE /api/portfolio/operations/{id}` | Operações da carteira |
| `POST /api/portfolio/import?filename=` | Importar extrato da B3 (o corpo é o arquivo) |
| `POST /api/export/transactions`, `POST /api/export/ir` | Gera a planilha do ano (corpo: `{"year": 2025}`) na pasta Downloads |
| `POST /api/export/month` | Gera o relatório do mês em PDF (corpo: `{"year": 2026, "month": 12}`) na pasta Downloads |
| `POST /api/export/show` | Abre o Explorer com a planilha ou o PDF selecionado (só arquivos da pasta de exportação) |
| `GET /api/categories`, `GET /api/budget`, `PUT /api/categories/{id}/budget` | Orçamento |
| `GET/POST /api/accounts`, `PUT/DELETE /api/accounts/{id}` | Contas |
| `GET/POST /api/goals`, `PUT/DELETE /api/goals/{id}`, `POST /api/goals/{id}/contribute` | Metas |
| `GET /api/alerts`, `POST /api/alerts/check`, `POST /api/alerts/{id}/dismiss` | Alertas |
| `POST /api/chat` | Conversa com a IA (streaming), com as ferramentas de `stonks_ai/llm/tools.py`; o que foi consultado vem entre caracteres `\x1e`; propostas de lançamento, em JSON entre `\x1d` (gravadas pela tela, nas rotas de sempre, ao confirmar) |
| `GET/PUT /api/settings`, `GET /api/settings/ollama-models` | Ajustes |
| `GET /api/boot` | Tema, ocultar valores e estado do bloqueio (liberada com o app bloqueado) |
| `GET /api/lock`, `POST /api/lock/unlock`, `POST /api/lock/lock`, `PUT /api/lock/pin`, `PUT /api/lock/timeout` | Bloqueio por PIN |
| `GET/PUT /api/lock/hello`, `POST /api/lock/unlock-hello` | Windows Hello: disponível neste PC?, ligar/desligar (ligar abre o diálogo do Windows), desbloquear |
| `GET /api/update`, `POST /api/update/check`, `POST /api/update/install`, `PUT /api/settings/auto-update` | Atualização automática: estado, procurar agora, instalar a versão baixada (o app fecha e reabre), ligar/desligar |
| `POST /api/lock/open`, `PUT /api/lock/password` | Senha do app: abrir o banco cifrado; definir, trocar ou remover a senha (cifra/decifra banco e backups) |
| `PUT /api/settings/hide-values` | Ocultar valores |
| `GET /api/category-rules`, `DELETE /api/category-rules/{estabelecimento}` | Regras de categoria aprendidas |
| `GET/POST /api/backups`, `POST /api/backups/{nome}/restore` | Listar, criar e restaurar backups (backup de outra senha: 428, e a senha vai no corpo como `password`) |
| `POST /api/backups/restore-file`, `POST /api/backups/open-folder` | Restaurar de um arquivo `.db` (senha de backup cifrado no cabeçalho `X-Backup-Password`, codificada como URL); abrir a pasta no Explorer |

## Logo

O desenho (quadrado azul com a linha do gráfico subindo) é um só em todo lugar:

| Onde | De onde vem |
|---|---|
| Barra lateral e aba (favicon) | SVG em `desktop/frontend/index.html` |
| Ícone da bandeja | `desktop/icon.py` (`image()`) |
| Janela, barra de tarefas, executável e instalador | `desktop/assets/stonks.ico`, gerado por `desktop/icon.py` |

Mudou o desenho? Altere o SVG e os pontos em `desktop/icon.py` e gere o `.ico` de novo com
`python -m desktop.icon`. Rodando pelo código-fonte, a janela usa o `.ico` e um AppUserModelID próprio,
senão o Windows mostraria a logo do Python na barra de tarefas.

## Próximos passos

O projeto é gratuito: nada que custe dinheiro entra (por isso o executável não é assinado; ver o README).

Nada definido por enquanto: Windows Hello (ADR 031) e relatório em PDF (ADR 032) fecharam a lista.
