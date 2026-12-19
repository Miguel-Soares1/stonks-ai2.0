# 📋 Stonks AI — Architecture Decision Records (ADR)

> **Propósito:** Registrar decisões arquiteturais importantes, incluindo contexto, alternativas consideradas e rationale.
> **Formato:** Baseado no template de Michael Nygard (http://thinkrelevance.com/blog/2011/11/15/documenting-architecture-decisions)

---

## ADR 001: Uso de LLM Local via Ollama

**Status:** ✅ Aceito  
**Data:** 2026  
**Tipo:** 🏗️ Fundação

### Contexto
Precisávamos de um modelo de linguagem para análise de ações e chat financeiro. As opções incluíam APIs cloud (OpenAI, Anthropic) ou execução local.

### Decisão
Optamos por **Ollama** com modelo padrão `llama3.2:3b`, executando localmente. (Desde o ADR 026 o padrão é `qwen2.5:3b`.)

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **OpenAI API** | Modelo mais poderoso, resposta rápida | Custo por token, dependência de internet, dados enviados para nuvem |
| **Anthropic Claude** | Similar à OpenAI | Mesmos problemas da OpenAI |
| **Hugging Face Transformers** | Mais controle, open-source | Mais complexo de configurar, maior footprint |
| **Ollama** | Simples de configurar, roda local, muitos modelos disponíveis | Performance dependente de hardware, modelos menores que GPT-4 |

### Consequências
- ✅ Privacidade total — dados nunca saem da máquina
- ✅ Zero custo operacional (exceto eletricidade)
- ✅ Fácil troca de modelo (`config.yaml`)
- ❌ Análises mais lentas em hardware modesto
- ❌ Qualidade da análise limitada ao modelo escolhido

---

## ADR 002: SQLite como Banco de Dados

**Status:** ✅ Aceito  
**Data:** 2026  
**Tipo:** 🏗️ Fundação

### Contexto
O projeto precisava de persistência para watchlist, histórico, transações financeiras e metas.

### Decisão
Optamos por **SQLite** com SQLAlchemy 2.0 e WAL mode.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **PostgreSQL** | Robusto, concorrência, recursos avançados | Setup complexo, servidor separado, overhead |
| **SQLite** | Zero configuração, arquivo único, embutido, rápido para dados locais | Sem concorrência real, sem autenticação, limitações de tamanho |
| **JSON file** | Simples de implementar | Sem queries, sem integridade, sem relacionamentos |
| **DuckDB** | Analytics-friendly, colunar | Ecossistema menor, menos maturidade |

### Consequências
- ✅ Zero configuração — `stonks init` cria o banco automaticamente
- ✅ Portabilidade — banco é um único arquivo; backup é copiar o arquivo
- ✅ WAL mode permite leitura durante escrita
- ❌ Não adequado para multi-usuário concorrente
- ❌ Limite prático de ~100GB (não será um problema para uso pessoal)

---

## ADR 003: Click + Rich para CLI

**Status:** ✅ Aceito  
**Data:** 2026  
**Tipo:** 🏗️ Fundação

### Contexto
Precisávamos de uma interface de linha de comando robusta e visualmente atraente.

### Decisão
Optamos por **Click** para definição de comandos e **Rich** para saída formatada.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **argparse** | Nativo do Python | Verboso, sem subcomandos elegantes, saída sem cor |
| **Click** | Decoradores, subcomandos, tipagem, autocomplete | Dependência externa |
| **Typer** | Moderno, tipado, async | Menos maturidade que Click |
| **Rich** | Tabelas, cores, markdown, gráficos ASCII | Dependência externa |
| **Textual** | TUI interativa | Complexidade extra, overkill inicial |

### Consequências
- ✅ CLI profissional com tabelas, cores, gráficos e spinners de carregamento
- ✅ Comandos tipados com validação automática
- ✅ Fácil adicionar novos comandos via decoradores
- ❌ Maior dependência externa (mas bibliotecas maduras e estáveis)

---

## ADR 004: yfinance como Fonte de Dados de Ações

**Status:** ✅ Aceito  
**Data:** 2026  
**Tipo:** 🏗️ Fundação

### Contexto
Precisávamos de uma fonte de dados para cotações, histórico e indicadores fundamentalistas de ações B3 e NYSE.

### Decisão
Optamos por **yfinance** (biblioteca Python que consome Yahoo Finance).

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **yfinance** | Gratuito, cobre B3 e NYSE, dados fundamentalistas | Não oficial, pode quebrar se Yahoo mudar API |
| **B3 API oficial** | Dados oficiais | Precisa de cadastro, limites de requisição, complexa |
| **Alpha Vantage** | API gratuita com limites generosos | Precisa de API key, limites por minuto |
| **Investing.com scraping** | Dados detalhados | Frágil, anti-scraping, manutenção constante |
| **Brapi.dev** | API brasileira focada em B3 | Serviço terceiro, limites, pode ficar indisponível |

### Consequências
- ✅ Dados gratuitos e sem necessidade de cadastro
- ✅ Cobertura global (B3 + NYSE na mesma lib)
- ✅ Dados fundamentalistas inclusos
- ❌ Risco de quebra se Yahoo Finance alterar API (documentado em [`licoes.md`](../licoes.md))
- ❌ Latência variável dependendo do servidor Yahoo

---

## ADR 005: Separação em Agentes

**Status:** ✅ Aceito  
**Data:** 2026  
**Tipo:** 🏗️ Design

### Contexto
A lógica de negócio precisava de uma estrutura que separasse análise financeira de finanças pessoais, mas compartilhasse funcionalidades comuns (LLM, banco).

### Decisão
Criamos uma hierarquia com `BaseAgent` (ABC) e especializações `FinancialAgent` e `PersonalFinanceAgent`.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Agentes separados sem base** | Simples inicialmente | Duplicação de código |
| **BaseAgent abstrata** | Reuso, polimorfismo, extensível | Complexidade inicial maior |
| **Serviço único monolítico** | Mais simples | Viola SRP, difícil de estender |
| **Micro-serviços** | Maior separação | Overhead absurdo para projeto local |

### Consequências
- ✅ Fácil adicionar novos agentes (estender `BaseAgent`)
- ✅ LLM e banco compartilhados via herança
- ✅ `execute()` e `save_to_history()` padronizados
- ❌ Acoplamento à classe base (mudanças afetam todos agentes)

---

## ADR 006: Remoção do Módulo de Vagas (Jobs)

**Status:** ✅ Aceito — **Implementado**  
**Data:** 2026
**Tipo:** 🗑️ Remoção

### Contexto
O módulo de vagas (LinkedIn, Indeed, Workana, Upwork) foi uma das primeiras funcionalidades implementadas. Com o tempo, os scrapers quebravam constantemente devido a mudanças nas páginas dos sites, exigindo manutenção frequente.

### Decisão
Removemos **todo o módulo de vagas** do código, incluindo agentes, coletores, modelos ORM e comandos CLI.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Manter e corrigir** | Funcionalidade disponível | Manutenção constante e frustrante |
| **Usar APIs oficiais** | Dados estáveis | APIs pagas e/ou com limites restritivos |
| **Remover completamente** | Reduz superfície de manutenção | Perde funcionalidade |
| **Manter mas desabilitar** | Código preservado | Dead code, confusão |

### Consequências
- ✅ Redução significativa na manutenção necessária
- ✅ Código mais enxuto
- ❌ 8 erros descobertos pós-remoção (documentados em [`licoes.md`](../licoes.md))
- ❌ Banner do CLI ainda exibe "Vagas" (bug conhecido a ser corrigido)
- ❌ Testes precisaram ser adaptados

### Lições Aprendidas
1. Scrapers são frágeis e devem ser evitados em funcionalidades principais
2. Remoção de módulos grandes requer verificação cuidadosa de imports em todo o código
3. Testes que dependem de módulos removidos precisam ser identificados previamente
4. Documentar erros encontrados ajuda a evitar repetição

---

## ADR 007: Adição do Módulo de Finanças Pessoais

**Status:** ✅ Aceito — **Implementado**  
**Data:** 2026
**Tipo:** 🆕 Adição

### Contexto
Após a remoção do módulo de vagas, o projeto precisava de uma direção mais alinhada com o propósito principal: finanças. Finanças pessoais é um complemento natural à análise de ações.

### Decisão
Adicionamos um módulo completo de finanças pessoais com 6 componentes:
1. Modelos de dados (Category, Transaction, FinancialGoal, Alert)
2. Categorizador automático por regras
3. Importadores de extrato (CSV, Excel, PDF)
4. Dashboard financeiro
5. Metas financeiras com análise de IA
6. Alertas inteligentes

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Módulo financeiro completo** | Alinhado com o propósito do projeto | Grande esforço de implementação |
| **Integração com APIs bancárias** | Dados reais automáticos | Complexidade, segurança, APIs fechadas |
| **Apenas importação manual** | Simples de implementar | Pouco valor para o usuário |
| **Usar biblioteca externa** | Menos código próprio | Dependência, falta de controle |

### Consequências
- ✅ Módulo coeso que complementa análise de ações
- ✅ Privacidade — extratos bancários processados localmente
- ✅ IA agrega valor real com análise de gastos e projeção de metas
- ❌ Grande aumento de código (~700+ linhas só no agente)
- ❌ Importação de PDF é frágil (formatos variam por banco)

---

## ADR 008: Interface Web com Streamlit

**Status:** ✅ Aceito  
**Data:** 2026
**Tipo:** 🏗️ Expansão

### Contexto
O CLI é poderoso, mas muitos usuários preferem interfaces gráficas. Precisávamos de uma UI web com baixo custo de desenvolvimento.

### Decisão
Optamos por **Streamlit** para a interface web, com **Plotly** para gráficos interativos.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Streamlit** | Rápido de prototipar, Python puro, estado gerenciado | Menos flexível que frameworks tradicionais |
| **Flask + Jinja** | Controle total | Muito mais código para o mesmo resultado |
| **FastAPI + React** | Moderno, performático | Stack JS separada, complexidade |
| **Gradio** | Focado em ML/IA | Menos flexível para UI geral |

### Consequências
- ✅ Mesmo código Python para CLI e Web
- ✅ Prototipagem rápida — app funcional em horas
- ✅ Gráficos interativos com Plotly
- ❌ Streamlit recarrega tudo a cada interação (não é SPA)
- ❌ Apenas um usuário por vez (arquitetura stateful)
- ❌ Webapp engessado para customizações visuais avançadas

---

## ADR 009: Uso de Códigos de Erro Estruturados

**Status:** ✅ Aceito  
**Data:** 2026
**Tipo:** 🏗️ Processo

### Contexto
Com a remoção do módulo de vagas, descobrimos múltiplos erros que não tinham sido antecipados. Precisávamos de um sistema para rastrear e documentar erros.

### Decisão
Adotamos um sistema de **códigos de erro** no formato `E-NNN` e `DB-NNN`, com documentação em [`licoes.md`](../licoes.md).

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Códigos de erro** | Rastreável, buscável, documentado | Overhead inicial |
| **Apenas logs** | Simples | Difícil de rastrear |
| **Exception classes** | Tipado, catch preciso | Mais código |
| **Sentry/APM** | Automático, monitoramento | Dependência externa |

### Consequências
- ✅ Erros facilmente rastreáveis e referenciáveis
- ✅ Base de conhecimento crescente
- ✅ Útil tanto para humanos quanto para IAs lerem
- ❌ Requer disciplina para manter atualizado

---

## ADR 010: Python Puro sem Type Hints Rigorosos

**Status:** ✅ Aceito  
**Data:** 2026  
**Tipo:** 🏗️ Fundação

### Contexto
Precisávamos definir o nível de tipagem no código Python.

### Decisão
Usamos **type hints** Python modernos (`Optional`, `List`, `Dict`, `Any`) mas não adotamos verificadores estritos como `mypy --strict`.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Type hints completos** | Documentação, IDE, mypy strict | Mais código, mais tempo |
| **Sem type hints** | Mais rápido de escrever | Menos documentado, IDE menos útil |
| **Pydantic/DataClasses** | Validação automática | Dependência extra, mais código |
| **Type hints moderados (atual)** | Equilíbrio entre clareza e agilidade | Proteção parcial |

### Consequências
- ✅ Código legível com hints nos pontos críticos
- ✅ IDEs conseguem autocomplete e detecção de erros básicos
- ❌ Não pegamos todos os erros de tipo em tempo de compilação
- ❌ Algumas funções têm `Any` que poderiam ser mais específicas

---

## ADR 011: WebApp Monolítico em um Único Arquivo

**Status:** ⚠️ Aceito (com ressalvas)  
**Data:** 2026
**Tipo:** 🏗️ Design

### Contexto
A interface web foi adicionada quando o projeto já tinha uma base CLI consolidada. Precisávamos de uma UI funcional rapidamente.

### Decisão
Todo o código Streamlit foi colocado em **um único arquivo** [`webapp/app.py`](../webapp/app.py) (~1900 linhas).

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Arquivo único** | Simples, rápido, sem preocupações com estrutura | Código monolítico, difícil de navegar |
| **Múltiplos módulos** | Organizado, testável, escalável | Mais arquivos, overhead de estrutura |
| **Pacote separado** | Separação clara entre CLI e Web | Complexidade de manutenção |

### Consequências
- ✅ Prototipagem e iteração muito rápidas
- ✅ Fácil de encontrar qualquer funcionalidade
- ❌ Arquivo com 1900+ linhas — difícil de manter
- ❌ Sem testes unitários para o webapp
- ❌ Refatoração em módulos menores é recomendada para o futuro

---

## ADR 012: Gerenciamento de Configuração via YAML

**Status:** ✅ Aceito  
**Data:** 2026  
**Tipo:** 🏗️ Fundação

### Contexto
O projeto precisava de configurações persistentes (modelo LLM, exchange padrão, preferências).

### Decisão
Optamos por **YAML** como formato de configuração, armazenado em [`data/config.yaml`](../data/config.yaml).

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **YAML** | Legível, suporta comentários, hierárquico | Sensível a indentação |
| **JSON** | Universal, parse nativo | Sem comentários, mais verboso |
| **TOML** | Simples, suportado pelo Python | Menos flexível para hierarquia |
| **.env** | Muito simples | Só chave=valor, sem estrutura |
| **Banco de dados** | Configuração dinâmica | Overhead para config simples |

### Consequências
- ✅ Configuração legível e editável manualmente
- ✅ Hierarquia natural para diferentes seções (LLM, stocks, finance)
- ✅ Fácil de versionar e comparar mudanças
- ❌ Erro de indentação pode quebrar a leitura

---

## Resumo de Decisões

| ADR | Decisão | Status | Impacto |
|---|---|---|---|
| 001 | LLM Local via Ollama | ✅ Aceito | Privacidade, zero custo, performance variável |
| 002 | SQLite + SQLAlchemy | ✅ Aceito | Zero config, portátil, sem concorrência |
| 003 | Click + Rich | ✅ Aceito | CLI profissional, dependências estáveis |
| 004 | yfinance | ✅ Aceito | Gratuito, global, risco de quebra |
| 005 | Agentes com BaseAgent ABC | ✅ Aceito | Reuso, extensibilidade, acoplamento |
| 006 | Remoção do módulo de vagas | ✅ Implementado | Menos manutenção, 8 erros pós-remoção |
| 007 | Adição de finanças pessoais | ✅ Implementado | Módulo coeso, grande aumento de código |
| 008 | Streamlit + Plotly | ✅ Aceito | Rápido, mesma linguagem, estado gerenciado |
| 009 | Códigos de erro estruturados | ✅ Aceito | Rastreável, buscável, documentado |
| 010 | Type hints moderados | ✅ Aceito | Equilíbrio clareza/agilidade |
| 011 | WebApp em arquivo único | ✅ Substituído | Refatorado em 12 módulos (ADR-013) |
| 012 | Config YAML | ✅ Aceito | Legível, hierárquico, versionável |
| 013 | Multi-Provider LLM + Fallback | ⛔ Substituído pela 025 | Ollama + DeepSeek + OpenAI, fallback chain |

---

## ADR 013: Arquitetura Multi-Provider LLM com Fallback Chain

**Status:** ⛔ Substituído pela ADR 025 (2026-10): as IAs na nuvem foram removidas  
**Data:** 2026-06  
**Tipo:** 🏗️ Refatoração

### Contexto

O ADR-001 determinou o uso exclusivo de Ollama como provider LLM. Com o tempo, identificámos limitações:
1. A qualidade das análises fundamentalistas é limitada pelo modelo local (Llama 3.2 3B)
2. Utilizadores sem GPU adequada têm latência elevada
3. O sistema ficava completamente sem IA se o Ollama não estivesse disponível

### Decisão

Refatoramos o cliente LLM para uma arquitetura multi-provider com fallback chain:

1. **Interface abstrata** `BaseLLMProvider` com métodos `generate()`, `generate_from_messages()`, `generate_stream()`, `is_available()`
2. **Providers concretos:**
   - `OllamaProvider` — execução local (refactor do antigo `OllamaClient`)
   - `DeepSeekProvider` — API REST deepseek.com (~$0.14/1M tokens, melhor custo/benefício)
   - `OpenAIProvider` — API REST openai.com (GPT-4o-mini, GPT-4o)
   - `OpenAICompatibleProvider` — qualquer API OpenAI-compatible (OpenRouter, Groq, etc.)
3. **Factory** `create_llm_client(config)` que instancia o provider correto
4. **FallbackChain** — wrapper que tenta provider primário, cai no fallback (Ollama) se falhar
5. **Suporte a variáveis de ambiente** na config (`${ENV_VAR}`)

### Alternativas Consideradas

| Alternativa | Prós | Contras |
|---|---|---|
| **Manter só Ollama** | Simplicidade | Sem fallback, qualidade limitada |
| **Substituir Ollama por API** | Melhor qualidade | Perde privacidade, custo, offline |
| **Multi-provider (escolhido)** | Flexibilidade, fallback, privacidade | Complexidade adicional |

### Consequências

- ✅ Sistema nunca fica sem IA (fallback chain)
- ✅ Utilizador pode escolher entre privacidade (local) e qualidade (remoto)
- ✅ Finanças pessoais podem permanecer 100% locais
- ✅ Suporte a qualquer API OpenAI-compatible
- ✅ Streaming via SSE para providers remotos
- ❌ Mais código para manter (5 providers + factory + chain)
- ❌ API keys precisam de ser geridas com segurança

### Migração

```yaml
# Antes (apenas Ollama):
llm:
  model: llama3.2:3b
  endpoint: http://localhost:11434

# Depois (multi-provider):
llm:
  provider: deepseek          # ollama | deepseek | openai | openai_compatible
  model: deepseek-chat
  api_key: ${DEEPSEEK_API_KEY}
  fallback_provider: ollama   # fallback local se API falhar
```

### Configuração Recomendada

| Perfil | Provider | Custo mensal (est.) |
|---|---|---|
| Privacidade máxima | `ollama` | $0 |
| Melhor custo/benefício | `deepseek` | ~$1-2 |
| Melhor qualidade | `openai` (GPT-4o) | ~$5-10 |
| Flexível | `openai_compatible` | Variável |

---

## ADR 014: Refatoração do WebApp Monolítico

**Status:** ✅ Aceito  
**Data:** 2026-06  
**Tipo:** 🏗️ Refatoração

### Contexto

O ADR-011 registou a decisão de manter o webapp num único ficheiro (~2144 linhas) para prototipagem rápida. Com o crescimento do projeto, a manutenção tornou-se difícil e os testes impossíveis.

### Decisão

Refatoramos o `webapp/app.py` de 2144 linhas para 12 módulos (~90 linhas o router principal):

```
webapp/
├── app.py              # Router principal (~90 linhas)
├── theme.py            # Tema CSS escuro
├── components/         # Componentes reutilizáveis
│   ├── sidebar.py      # Barra lateral
│   ├── metrics.py      # Cards de métricas
│   └── charts.py       # Gráficos Plotly
└── pages/              # Páginas (1 ficheiro por página)
    ├── dashboard.py, chat.py, quote.py, history.py,
    ├── analyze.py, compare.py, watchlist.py,
    ├── finance.py, goals.py, alerts.py, config.py
```

### Consequências

- ✅ Cada página é isolada e testável
- ✅ Componentes reutilizáveis (sidebar, métricas, gráficos)
- ✅ Navegação mais rápida (menos código para o Streamlit processar)
- ✅ Fácil adicionar novas páginas
- ❌ Mais ficheiros para gerir (12 vs 1)

---

## ADR 015: App Desktop (pywebview + FastAPI) no lugar do Streamlit

**Status:** ✅ Aceito — todas as telas migradas para `desktop/`; o Streamlit (`webapp/`), a landing page e o dashboard público (`site/`) foram removidos em 20/10/2026: a landing descrevia um produto web/pago que não existe mais, e o app é local-first.
**Data:** 2026-10
**Tipo:** 🏗️ Refatoração

### Contexto
O ADR 008 já registrava os limites do Streamlit: recarrega a página inteira a cada interação, é difícil de personalizar visualmente e exige `streamlit run`. O objetivo agora é distribuir o Stonks AI como um executável para Windows, com uma interface própria.

### Decisão
Uma API local **FastAPI** sobre os agentes existentes, um frontend em **HTML/CSS/JS** sem etapa de build e uma janela nativa **pywebview** (WebView2), empacotados com **PyInstaller** (`--onedir`). No executável, os dados vão para `%APPDATA%\StonksAI`.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **pywebview + FastAPI + HTML/JS** | Controle visual total, agentes reaproveitados sem mudança, API reutilizável (ex.: celular) | Duas linguagens (Python + JS) |
| **NiceGUI (native=True)** | Tudo em Python | Teto de design menor, preso aos componentes da biblioteca |
| **Flet** | Tudo em Python, visual moderno | Gráficos mais limitados, ecossistema menor |
| **Tauri / Electron + Python sidecar** | Instalador menor (Tauri) | Rust/Node na cadeia de build, mais complexidade |

### Consequências
- ✅ Visual e interação sem as amarras do Streamlit
- ✅ CLI e agentes continuam iguais; a API é só uma camada fina
- ✅ Dados do usuário fora da pasta do programa (instalável em Program Files)
- ❌ Executável grande (~260 MB, principalmente pandas, numpy e pymupdf)
- ❌ Executáveis PyInstaller podem gerar alertas de antivírus; requer instalador e, idealmente, assinatura
- ❌ A API local precisa de um token para não ficar acessível a outros processos da máquina

---

## ADR 016: Segredos e acesso local — chave da IA no cofre do sistema e bloqueio por PIN

**Status:** ✅ Aceito (o PIN). A parte do cofre saiu com a ADR 025: sem IA na nuvem, não há chave para guardar
**Data:** 2026-10
**Tipo:** 🔒 Segurança

### Contexto
A chave de uma IA na nuvem era salva em texto puro no `config.yaml` (Lição #5 de junho já apontava o risco). E o app desktop abria direto nas finanças: num computador compartilhado, qualquer pessoa via tudo.

### Decisão
- **Chave da IA:** vai para o cofre do sistema via `keyring` (Gerenciador de Credenciais no Windows). O `config.yaml` guarda só o marcador `@keyring`. Referências `${VARIAVEL}` continuam no config, porque não são segredo. Chaves antigas em texto puro são migradas ao abrir o app (`stonks_ai/credentials.py`). Sem cofre disponível (Linux sem serviço de chaves, Streamlit Cloud), volta a salvar no config.
- **PIN opcional:** hash scrypt com sal no config. Com PIN, o **middleware da API** responde `423` a qualquer rota de dados até o desbloqueio; só `/api/boot`, `/api/status`, `GET /api/lock`, `/api/lock/unlock` e `/api/lock/lock` ficam livres (trocar o PIN e o tempo de bloqueio exige estar desbloqueado). O desbloqueio vive só na memória (reabrir o app pede o PIN) e expira após um tempo sem uso (5 min a 1 h, ou só ao abrir). Erros seguidos aumentam a espera (5 s, 10 s, 20 s... até 5 min), contando também o PIN atual errado ao trocar ou remover o PIN. Código em `desktop/lock.py`.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **keyring + PIN na API** | Usa o cofre do SO; o bloqueio vale para qualquer cliente da API, não só para a tela | PIN não criptografa o banco |
| Criptografar o `config.yaml` | Tudo num arquivo | Onde guardar a chave de criptografia? Volta ao mesmo problema |
| Criptografar o banco (SQLCipher) | Protege os arquivos em disco | Dependência nativa no build; PIN esquecido = dados perdidos |
| Windows Hello | Biometria, sem PIN para lembrar | API do Windows via pywebview é complexa; ficou para depois (feito na ADR 031) |
| Bloqueio só no frontend | Simples | Qualquer programa com o token leria a API |

### Consequências
- ✅ Nenhum segredo da IA em texto puro no disco
- ✅ O bloqueio é aplicado no servidor, não é só uma tela por cima
- ❌ O PIN protege o app aberto, não os arquivos: quem entra na conta do Windows lê a pasta de dados
- ❌ PIN esquecido exige apagar `security.pin_hash` no `config.yaml` com o app fechado (documentado no TROUBLESHOOTING)

---

## ADR 017: Backup pela API de backup do SQLite

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 🗄️ Dados

### Contexto
Todos os dados ficam num único arquivo SQLite. Sem backup, um arquivo corrompido ou uma importação errada não tinham volta.

### Decisão
`stonks_ai/backup.py` usa `sqlite3.Connection.backup()`: copia o banco com segurança mesmo com o app aberto em modo WAL. As cópias ficam em `DATA_DIR/backups/stonks-AAAAMMDD-HHMMSS[-motivo].db`. Há um backup automático por semana (guarda os 8 últimos), backup manual e restauração da lista ou de um arquivo `.db` escolhido. Antes de restaurar, o app salva uma cópia do estado atual (`-antes`). O arquivo restaurado precisa passar no `PRAGMA integrity_check` e ter as tabelas do Stonks AI; nomes de backup são validados por regex (sem `../`).

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **API de backup do SQLite** | Consistente com WAL e app aberto; sem dependência | Cópia inteira a cada vez |
| Copiar o arquivo `.db` | Trivial | Pode copiar no meio de uma escrita; ignora o `-wal` |
| Exportar CSV/JSON | Legível | Restaurar exige reimportar e recriar relações |
| Sincronizar com a nuvem | Protege contra perder o PC | Dados saem da máquina (contra o ADR 001) |

### Consequências
- ✅ Dá para desfazer importações e restaurações
- ✅ O botão "Abrir pasta" facilita copiar os backups para um pendrive ou nuvem por conta própria
- ❌ Os backups ficam na mesma máquina; perder o computador perde os backups

---

## ADR 018: Transações recorrentes criadas quando a data chega

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 💰 Finanças

### Contexto
O modelo `Transaction` já tinha `is_recurring`, `recurring_frequency` e `recurrence_id`, mas nenhuma tela os usava. Aluguel, salário e assinaturas precisavam ser lançados à mão todo mês.

### Decisão
Uma série é o grupo de transações com o mesmo `recurrence_id` (`stonks_ai/utils/recurrence.py`). A primeira define o dia de referência; a mais recente é o modelo das próximas (editar o valor da última vale daqui para frente). As ocorrências são **materializadas como transações normais quando a data chega** (ao abrir o app e ao carregar o Início), nunca adiantadas. A data da última ocorrência gerada fica em `user_preferences` (`recurrence_last:<id>`), para que uma ocorrência excluída não seja recriada. Recuperar o atraso tem teto de 60 ocorrências por série.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Materializar ao chegar a data** | Relatórios, orçamento e alertas funcionam sem mudança; dá para editar uma ocorrência | Precisa de um gatilho (abertura do app e Início) |
| Gerar o ano inteiro de uma vez | Simples | Polui o mês com lançamentos futuros; editar a série vira pesadelo |
| Calcular virtualmente nas consultas | Sem linhas extras no banco | Toda consulta (resumo, orçamento, alertas) teria que conhecer a regra |

### Consequências
- ✅ Nenhum código de relatório precisou mudar
- ✅ "Recorrentes no próximo mês" no Início (janela de 31 dias, para uma conta mensal sempre aparecer)
- ❌ Com o app fechado, as ocorrências só aparecem na próxima abertura

---

## ADR 019: Números do insight calculados pelo código; a IA só explica

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 🤖 IA

### Contexto
O design do Figma Make propunha um card "Você pode economizar R$ 540" escrito pela IA. A avaliação (`evals/`) mede justamente os "números sem lastro" que os modelos locais pequenos inventam, e um número errado na tela inicial de um app financeiro destrói a confiança.

### Decisão
`stonks_ai/utils/insights.py` calcula os insights em Python: (1) a categoria com o maior aumento em reais, comparando **os mesmos N dias** do mês anterior quando o mês está em andamento; (2) a categoria que vai estourar o limite do orçamento no ritmo atual. Variações abaixo de R$ 50 ou 20% são ignoradas. O card mostra o número calculado; o botão "Entender com a IA" abre o chat com uma pergunta pronta que já contém esses números.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Código calcula, IA explica** | Número sempre correto; funciona sem IA | Menos "mágico" |
| IA gera o insight inteiro | Texto mais rico | Modelos de 1–3B inventam valores |
| IA gera e o código confere os números | Texto rico e verificado | Complexo; resposta lenta na tela inicial |

### Consequências
- ✅ O Início abre rápido e sem depender do Ollama
- ✅ Mesma regra vale para o futuro: números na tela vêm do banco, não do modelo
- ❌ Só dois tipos de insight por enquanto

---

## ADR 020: Categorização por regras aprendidas antes da IA

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 💰 Finanças

### Contexto
A categorização tinha três problemas: palavras-chave casavam com pedaços de palavras ("DOC" pegava "DOCES"); o aprendizado por correção nunca era chamado pelo app e seu filtro descartava quase todas as palavras; e o importador tinha uma cópia separada da lógica. Além disso, `categorize_with_llm` existia mas **nenhum código a chamava**: a avaliação media a IA num caminho que o app não usa.

### Decisão
Um único `Categorizer` para importação, transação manual e edição, nesta ordem:
1. **Regra aprendida:** ao corrigir a categoria de uma transação, o estabelecimento (`merchant_key`: "COMPRA CARTAO PANVEL FARMACIAS LJ 33" vira "PANVEL FARMACIAS") passa a ir sempre para a categoria escolhida. Transações do mesmo estabelecimento que estavam na mesma categoria antiga são corrigidas junto. As regras ficam em `user_preferences` (`cat_rule:<estabelecimento>`) e podem ser apagadas em Orçamento.
2. **Palavra-chave como palavra inteira**, sem acento e aceitando plural, ganhando a mais específica ("AMAZON PRIME" vence "POSTO").
3. **Regra sugerida pela IA** (`cat_ai:<estabelecimento>`), ver abaixo.
4. **"Outros".**

A IA continua fora da importação. Quando há transações em "Outros", a tela Transações mostra **"Organizar com IA"**: a IA local é chamada **uma vez por estabelecimento** (não por transação), em lotes de 10, os mais frequentes primeiro. A resposta vira regra da IA, as transações daquele estabelecimento em "Outros" são movidas e as próximas já entram na categoria. Respostas "Outros" também são guardadas, para não perguntar de novo. Despesas nunca vão para categorias de receita (`INCOME_CATEGORIES`). As regras da IA aparecem em Orçamento marcadas como "Sugerida pela IA" e perdem para qualquer correção do usuário.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Regras aprendidas + palavras-chave** | Instantâneo, local, previsível, melhora com o uso | Primeira vez de um estabelecimento novo cai em "Outros" |
| IA para tudo que não casar | Acerta estabelecimentos novos | ~0,5 s por transação; extrato de 300 linhas trava a importação |
| Adicionar as palavras da descrição às palavras-chave (aprendizado antigo) | Já existia | Palavras genéricas ("PAGAMENTO") contaminam a categoria inteira |

### Consequências
- ✅ Corrigir uma vez resolve todas as transações daquele estabelecimento, inclusive nas próximas importações
- ✅ Cache compartilhado: uma regra aprendida vale na próxima importação sem reiniciar
- ✅ Estabelecimentos novos podem ser organizados pela IA sem travar a importação: 12 estabelecimentos levaram de 5 a 10 s com o llama3.2:3b
- ✅ A IA de categorização é sempre a local (`get_local_llm_client`): o extrato não vai para a nuvem
- ❌ Modelos pequenos erram cerca de 1 em 6 (84% na avaliação). Por isso a IA sugere em vez de decidir sem mostrar: a origem fica visível e uma correção do usuário vence

---

## ADR 021: Carteira calculada a partir das operações, com importação dos extratos da B3

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 💰 Finanças

### Contexto
O app mostrava cotações e finanças do dia a dia, mas não sabia o que a pessoa tem investido. Não há API de corretora para pessoa física no Brasil; a fonte confiável e gratuita é a **Área do Investidor da B3**, que exporta em Excel o extrato de **Negociação** (compras e vendas, desde novembro de 2019) e o de **Movimentação** (proventos, desdobramentos, bonificações, liquidações, renda fixa).

### Decisão
- Uma tabela só, `investment_operations` (compra, venda, dividendo, JCP, rendimento, desdobramento/bonificação, grupamento). **Posições não são guardadas**: quantidade, preço médio, lucro realizado e proventos são recalculados das operações a cada consulta (`stonks_ai/utils/portfolio.py`). Corrigir ou apagar uma operação antiga corrige tudo depois dela.
- **Preço médio pelo método da Receita Federal:** taxas entram no custo da compra; vendas não mudam o preço médio; desdobramento soma cotas sem custo; bonificação soma pelo custo atribuído; grupamento tira cotas sem mudar o custo. Na mesma data, compras antes das vendas (day trade).
- **Importador da B3** (`collectors/finance/b3_importer.py`) reconhece o arquivo pelo cabeçalho, não pelo nome. Compras e vendas vêm só da Negociação; as liquidações que aparecem na Movimentação dois dias depois são ignoradas, para não contar duas vezes. Ticker do fracionário (`PETR4F`) vira `PETR4`. Opções, termo, renda fixa, Tesouro, aluguel e frações são ignorados e listados no aviso da importação. Grupamentos não são importados (o formato varia); lançam-se à mão.
- Cada linha importada ganha uma chave (`import_key`, hash da linha + ordem entre linhas idênticas): **importar o mesmo período de novo não duplica nada**, e duas compras iguais no mesmo dia continuam duas.
- Só ativos da B3 (ações, units, FIIs, ETFs, BDRs), todos em reais. Sem cotação (sem internet), o ativo entra no patrimônio pelo custo e a tela avisa.
- Venda maior que as compras conhecidas (compras anteriores a 2019) não trava: a posição é marcada como incompleta e o lucro é calculado só sobre as cotas conhecidas.
- No Início, um cartão "Investimentos" com o valor da carteira e o patrimônio (contas + carteira), carregado à parte para as cotações não atrasarem o resto da tela.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Recalcular das operações** | Uma fonte de verdade; corrigir o passado é só editar uma linha | Recalcula a cada consulta (milissegundos para milhares de operações) |
| Guardar a posição e atualizar a cada operação | Leitura direta | Apagar ou corrigir uma operação antiga exige reprocessar tudo de qualquer jeito |
| Compras e vendas pela Movimentação (liquidação) | Um arquivo só | Data de liquidação (D+2) em vez da data do negócio; preço médio e IR pedem a data do pregão |
| Integração com corretoras | Automático | Não existe API para pessoa física (ver Roadmap) |

### Consequências
- ✅ Dois arquivos da B3 montam a carteira inteira desde 2019, sem digitar nada
- ✅ Reimportar é seguro; a tela diz o que foi ignorado e por quê
- ✅ Preço médio igual ao que a Receita pede, base para o relatório de IR (exportação, próximo item do Roadmap)
- ❌ Sem taxas de corretagem e emolumentos (a B3 não informa); quem quiser exatidão lança à mão
- ❌ Ativos fora da B3 e cripto ainda não entram

---

## ADR 022: Rentabilidade ponderada no tempo, dia a dia, contra CDI e Ibovespa

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 💰 Finanças

### Contexto
O "resultado sobre o preço médio" da carteira não serve para comparar com o CDI e o Ibovespa: com aportes ao longo do tempo, ele mistura o desempenho dos ativos com o momento de cada aporte (exemplo em [`docs/CARTEIRA.md`](CARTEIRA.md), seção 5: o mesmo ano dá +3,6% ou +13% conforme o método).

### Decisão
- **Retorno ponderado no tempo (TWR), diário** (`stonks_ai/utils/performance.py`): em cada pregão, `(valor no fim + vendas + proventos) / (valor anterior + compras) − 1`, encadeado. É o sistema de cotas dos fundos.
- **CDI:** série 12 do SGS do Banco Central, encadeada dia útil a dia útil. **Ibovespa:** `^BVSP` no yfinance. Os pregões do Ibovespa formam o calendário.
- **Preços históricos sem o ajuste de desdobramento:** o yfinance divide os preços antigos pelos desdobramentos e bonificações; a carteira multiplica de volta, porque usa as cotas que existiam em cada dia (que já incluem o desdobramento lançado).
- Busca dos dados (`collectors/stocks/benchmarks.py`) separada do cálculo, que recebe tudo pronto e é testado sem internet. Cache em memória de 1 hora.
- Sem internet, a tela continua: o que faltar (CDI, Ibovespa, histórico de um ativo) aparece como indisponível, e o ativo sem histórico vale o preço da última operação.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **TWR diário** | Comparável a índices; padrão dos fundos | Precisa do histórico de preços de cada ativo |
| TWR mensal (Dietz modificado) | Menos dados | Aproxima os fluxos dentro do mês; erra mais com aportes grandes |
| Taxa interna de retorno (TIR) | Mede a experiência do dinheiro do investidor | Não é comparável ao CDI e ao Ibovespa, que não têm aportes |
| Guardar os preços históricos no SQLite | Abre sem internet; mais rápido | Mais código e migração; o cache em memória basta por enquanto |

### Consequências
- ✅ "% do CDI", últimos 12 meses e no ano, os números que o investidor brasileiro usa
- ✅ Uma carteira com 5 ativos desde 2025 calcula em cerca de 2 s na primeira vez e instantaneamente depois
- ❌ Proventos entram na data de pagamento (a do extrato), não na data ex: a curva oscila um pouco entre as duas
- ❌ Provento recebido depois de vender tudo não entra (não há valor investido naquele dia)
- ❌ Precisa de internet na primeira abertura de cada sessão do app

---

## ADR 023: Exportação para Excel gravada pelo app na pasta Downloads

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 🖥️ Interface

### Contexto
O roadmap pedia exportar transações e a posição em 31/12 para o IR. A janela do pywebview não baixa arquivos como um navegador, então um link de download não funciona no executável.

### Decisão
- A API monta a planilha com `openpyxl` (`stonks_ai/reports.py`) e **grava na pasta Downloads** (ou em `<dados>/exportacoes` se ela não existir), sem sobrescrever (`nome (2).xlsx`). A tela mostra onde salvou e oferece "Mostrar na pasta", que abre o Explorer com o arquivo selecionado.
- A rota que abre o Explorer só aceita um **nome** de arquivo `.xlsx` que exista na pasta de exportação, nunca um caminho: assim ela não vira um jeito de abrir qualquer arquivo do computador.
- Totais como fórmulas `SUM`, valores com formato de moeda, cabeçalho fixo e filtro na aba de transações.
- O relatório do IR organiza os dados (custo em 31/12, proventos, vendas com resultado) e **não calcula imposto**: separar ações de FIIs, ETFs e units exigiria um cadastro de tipos que o app não tem, e um DARF errado é pior que nenhum.
- Excel primeiro; PDF fica para depois, se fizer falta.

### Consequências
- ✅ Funciona igual no executável e no navegador em modo desenvolvimento
- ✅ A planilha é editável: o usuário pode corrigir e os totais acompanham
- ❌ O usuário não escolhe a pasta (é sempre Downloads); o diálogo mostra o caminho
- ❌ Sem cálculo de imposto; a planilha avisa e aponta para os informes das corretoras

---

## ADR 024: Criptomoedas na carteira, em reais pelo dólar e pelo câmbio

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 💰 Finanças

### Contexto
O roadmap pedia cripto dentro da carteira, começando pelo yfinance. Ao testar, o Yahoo não tinha mais os pares em reais (`BTC-BRL` responde "not found"), só os pares em dólar.

### Decisão
- **Preço em reais = par em dólar (`BTC-USD`) × câmbio (`BRL=X`) do mesmo dia**, no histórico e na cotação. No fim de semana vale o câmbio do último dia útil (`stonks_ai/collectors/crypto.py`).
- **Lista fechada** de 19 moedas conferidas no Yahoo. Moedas menores têm símbolos instáveis (UNI virou `UNI7083-USD`); aceitar qualquer código arriscaria mostrar o preço de outra moeda.
- Mesma tabela de operações, sem coluna nova: o tipo do ativo sai do código (`BTC` é cripto, `PETR4` é B3). Cripto aceita só compra e venda; quantidades fracionárias já cabiam no `Float`.
- No relatório do IR, cripto tem o próprio texto em Bens e direitos (custo total, grupo 08) e colunas separadas em Vendas por mês, porque a isenção mensal é outra.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Dólar × câmbio no yfinance** | Uma fonte só, já usada no app; histórico longo | Duas consultas por moeda; variação do dia mistura cripto e dólar |
| CoinGecko em reais | Preço direto em BRL, milhares de moedas | Outro serviço, limite de requisições sem chave, histórico gratuito limitado |
| Qualquer código como cripto | Aceita tudo | Código errado vira outra moeda sem aviso |

### Consequências
- ✅ BTC, ETH e as principais entram no patrimônio, na rentabilidade contra CDI/Ibovespa e no relatório do IR
- ✅ A rentabilidade usa o preço em reais de cada dia, como as ações
- ❌ Moedas fora da lista não entram (CoinGecko fica para quando alguém pedir)
- ❌ Staking, airdrops e taxas pagas em cripto não têm tipo próprio: lançam-se como compra (com o custo) ou não se lançam

---

## ADR 025: Só IA local (Ollama); IAs na nuvem removidas

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 🤖 IA

### Contexto
A ADR 013 trouxe DeepSeek, OpenAI e APIs compatíveis, com fallback para o Ollama. Nenhuma estava em uso (as duas pastas de dados do Miguel usavam o Ollama, sem chave salva), e o projeto passou a ter uma regra: **nada pago**. As IAs na nuvem cobram por uso e mandam cotações e resumos do mês para fora do computador.

### Decisão
- A IA é sempre o Ollama local. Saíram os providers remotos, o `FallbackChain`, o módulo do cofre de chaves (`stonks_ai/credentials.py`) e a dependência `keyring`.
- Ajustes mostra só o modelo instalado, o endereço do Ollama e a temperatura.
- Ao abrir, o `config.yaml` perde `provider`, `api_key`, `base_url`, `fallback_provider` e `local_model`. Quem usava um modelo remoto volta para o modelo padrão do Ollama (o nome remoto não existe lá).
- O esforço de qualidade vai para a IA local: modelos pequenos, prompts com os dados calculados pelo código (ADR 019) e medição com `evals/`.

### Consequências
- ✅ Gratuito e privado por construção: não existe caminho para os dados saírem
- ✅ Menos código e uma dependência a menos (`keyring`) para empacotar
- ❌ A qualidade depende do computador: modelos maiores respondem melhor, mas usam mais memória
- ❌ Sem o Ollama aberto, os recursos de IA ficam indisponíveis (o resto do app funciona)

---

## ADR 026: A IA do chat consulta o app (ferramentas), com qwen2.5:3b como padrão

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 🤖 IA

### Contexto
Perguntado "quanto está a PETR4?", o chat respondia que não tinha acesso a dados em tempo real, embora o próprio app busque cotações. Também não sabia nada das finanças do usuário. O pedido foi que a IA usasse o resto do app, só com a informação pedida.

### Decisão
- **Ferramentas** (`stonks_ai/llm/tools.py`), todas só de leitura: `cotacao`, `indicadores`, `resumo_do_mes`, `transacoes`, `contas`, `carteira`, `metas`, `orcamento`, `watchlist` e `calcular` (aritmética pela árvore da expressão, sem `eval`). Os resultados vêm curtos e já formatados ("R$ 1.234,56", "+0,36%"; P/L com "não é valor em reais").
- **Conversa em rodadas** pelo `chat` do Ollama com `tools`, em streaming; até 3 rodadas de ferramentas e uma última sem elas. O que foi consultado vai para a tela entre caracteres `\x1e` e aparece como "Consultei: cotação de PETR4"; não volta para a IA como histórico.
- **Proteções contra número inventado**, cada uma medida em `evals/tools_eval.py`:
  - ativo citado na pergunta (código da B3 ou cripto pelo nome) é consultado pelo app antes do modelo, inclusive em "e dela?" (ativo da pergunta anterior);
  - a conversa anterior vai como contexto no prompt de sistema, não como mensagens (com mensagens, o qwen2.5:3b copiava o formato e inventava o preço);
  - mês citado e esquecido pelo modelo é completado; código de ativo inválido é recusado sem ir à internet;
  - a tela avisa quando uma resposta tem valores em R$ sem nenhuma consulta ("podem ser só exemplos").
- **Prompt de sistema do chat curto**, com as regras de segurança (não prever preços, golpes, não recomendação); o longo atrapalhava a escolha das ferramentas.
- **Modelo padrão `qwen2.5:3b`** (antes `llama3.2:3b`): 93% contra 80% nas ferramentas, 100% contra 95% em conceito, mesma segurança e 0,4 GB a menos de memória. Quem já tem o app continua com o modelo que escolheu; troca em Ajustes.
- Modelo sem suporte a ferramentas (ex.: `gemma3`) continua funcionando como antes, sem consultar o app.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Ferramentas + proteções no código** | O modelo decide nos casos ambíguos; o código garante os casos em que errar seria inventar um número | Mais código no caminho do chat |
| Só ferramentas, confiando no modelo | Simples | Em pergunta de seguimento o modelo de 3B pulava a ferramenta e inventava o preço |
| Pôr todos os dados no prompt sempre | Sem decisão do modelo | Prompt grande (lento e caro em memória) e cotações buscadas sem necessidade |
| Modelo maior (7B+) | Escolhe melhor | 2 a 3 vezes mais memória; o objetivo é rodar bem em computador comum |

### Consequências
- ✅ "Quanto está a PETR4?", "quanto gastei com iFood?", "como está minha meta?" respondem com os números do app
- ✅ O usuário vê o que a IA consultou; resposta sem consulta com valores em R$ ganha um aviso
- ✅ Decisões medidas e repetíveis (`python -m evals.tools_eval`)
- ❌ Uma pergunta com ativo citado sempre busca a cotação (cerca de 1 s), mesmo quando não era preciso
- ❌ Categorização com o `qwen2.5:3b`: 81% contra 84% do `llama3.2:3b` (31 casos), porque o modelo é um só
- ❌ Só leitura: a IA ainda não lança transações nem mexe em metas (feito no ADR 027)

---

## ADR 027: A IA prepara lançamentos e o usuário confirma na tela

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 🤖 IA

### Contexto
Com as ferramentas de leitura (ADR 026), o chat responde com os dados do app, mas não fazia nada: "gastei 45 no iFood" terminava em "vá até Transações e lance". O próximo passo combinado foi a IA lançar no app, sempre com um botão de confirmar. Um modelo de 3B erra argumentos (valor, data, nome da meta) e às vezes escolhe a ferramenta errada; gravar direto seria arriscado.

### Decisão
- **Três ferramentas de lançamento** em `stonks_ai/llm/tools.py`: `lancar_transacao` (gasto ou receita, data, categoria e conta opcionais), `aportar_meta` e `adicionar_watchlist` (com preço-alvo opcional).
- **Nenhuma grava.** Cada uma confere e completa os argumentos e devolve uma **proposta**: título, linhas para mostrar e o corpo exato da rota do app. A proposta vai para a tela em JSON entre caracteres `\x1d`; o modelo recebe só "AINDA NÃO FOI LANÇADO: o usuário precisa clicar em Confirmar".
- **Quem grava é a tela**, ao clicar em Confirmar, pelas mesmas rotas dos formulários (`POST /api/transactions`, `/api/goals/{id}/contribute`, `/api/watchlist`), com as mesmas validações. A rota é escolhida pela tela a partir do tipo da proposta; a IA não escolhe endereço. Cancelar não grava nada. Depois de confirmar, a tela aberta atrás do painel flutuante é redesenhada.
- **O que o código confere antes de propor:** valor positivo ("45,90", "R$ 1.200,00", -45); data ("hoje", "ontem", "05/10", AAAA-MM-DD); categoria e conta pelo nome sem acento; meta pelo nome (com uma só meta ativa, "minha meta" é ela); ativo existente, fora da watchlist e que não seja cripto. Erro volta ao modelo, que explica ("Metas ativas: Viagem, Reserva").
- **Correções de erros medidos dos modelos** (`evals/tools_eval.py`, 16 casos novos):
  - data que a pergunta não cita é descartada: o modelo inventava uma data do ano em que foi treinado;
  - "recebi 3.500 de salário" pedido como aporte numa meta "salário" (qwen2.5:3b) vira receita;
  - conta citada na frase ("no Nubank") e esquecida pelo modelo é completada;
  - descrição que é só a data ("hoje") é recusada;
  - pedido de watchlist não dispara a consulta automática de cotação.
- **A tela avisa** quando o modelo diz que preparou algo e não há proposta ("Nenhum lançamento foi preparado").

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Proposta + confirmar na tela** | Nada é gravado sem o usuário ver os valores; reaproveita rotas e validações | Um clique a mais |
| Gravar direto e oferecer "desfazer" | Mais rápido | Um erro do modelo vira dado errado até alguém notar; desfazer aporte e recorrente é complicado |
| A IA abre o formulário preenchido | Usa a tela que já existe | Tira o usuário da conversa; o painel flutuante perderia o contexto |
| Rota nova de "executar proposta" | Um endpoint só | Mais um caminho de escrita para proteger, com validações duplicadas |

### Consequências
- ✅ "Gastei 45,90 no iFood", "guardei 300 na meta da viagem", "adiciona a WEGE3 na watchlist com alvo de 60" e "recebi 3.500 de salário no Nubank" viram um cartão com Confirmar; testado com o qwen2.5:3b real, tudo gravado certo
- ✅ qwen2.5:3b: 93% nas ferramentas (57 de 61), acertando os 11 pedidos de lançamento, sem piorar nos casos antigos
- ✅ Testes: a proposta é aceita pelas rotas reais; e2e clicando em Confirmar e Cancelar
- ❌ llama3.2:3b às vezes chama `adicionar_watchlist` quando a pergunta só quer ver a watchlist (a proposta aparece e o usuário cancela)
- ❌ Em pergunta de seguimento ("lança mais 38 de hoje"), o modelo nem sempre pega o estabelecimento da conversa anterior; o app recusa e a IA pergunta
- ❌ Ainda não lança operações da carteira (compra e venda de ativos); feito no ADR 028

---

## ADR 028: A IA prepara operações da carteira

**Status:** ✅ Aceito
**Data:** 2026-10
**Tipo:** 🤖 IA

### Contexto
O ADR 027 deixou a IA preparar gastos, aportes e itens da watchlist, mas compras, vendas e proventos ainda tinham de ser lançados no formulário da Carteira. Uma operação errada pesa mais que um gasto errado: muda o preço médio, o resultado e o relatório do IR. Os erros típicos de um modelo de 3B aqui são confundir o preço de uma cota com o total e mandar a compra de um ativo como gasto comum.

### Decisão
- **Uma ferramenta nova, `lancar_operacao`** (compra, venda, dividendo, JCP, rendimento), no mesmo esquema do ADR 027: só proposta; quem grava é o botão Confirmar, por `POST /api/portfolio/operations`.
- **As regras são as da tela.** `portfolio.check_operation()` saiu de `add_operation()` e confere o código, a data e a venda maior que a posição **antes** de o cartão aparecer. Assim, o Confirmar não falha e o erro volta para a IA explicar.
- **Preço ou total:** com o total e a quantidade, o preço vem da divisão. Sem preço nem total, a ferramenta recusa e a IA pergunta; o app nunca usa a cotação do momento como preço pago.
- **O cartão ajuda a conferir:** quantidade, preço de uma cota, total, taxas, "Fica com" (posição depois da operação) e, numa operação dos últimos 31 dias com preço a mais do dobro ou a menos da metade da cotação de hoje, uma linha "Atenção".
- **Correções no código para erros medidos** (`normalize_call`, 11 casos novos em `evals/casos_ferramentas.jsonl`):
  - compra, venda ou provento de um ativo citado na frase, mandado como `lancar_transacao`, vira `lancar_operacao`;
  - o tipo que a frase diz ("vendi") vale mais que o do modelo; quantidade e preço que a frase diz ("100 PETR4 a 38", "a 160 cada") completam os que faltam;
  - "pagando 4.100 no total" mandado como preço vira total; dividendo mandado como "1 cota a 32,40" vira valor recebido;
  - "ontem" na frase vale mais que a data calculada pelo modelo (valia também para gastos: o qwen mandava a data de hoje);
  - "comprei 100 PETR4" não dispara a consulta automática de cotação, que é para perguntas.
- **Fora do chat:** desdobramento, bonificação e grupamento continuam na tela da Carteira e na importação da B3.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Ferramenta própria com as regras da tela** | O cartão só aparece se a operação puder ser gravada; mensagens iguais às do formulário | Uma ferramenta a mais na lista do modelo |
| Usar a cotação de agora quando faltar o preço | Menos perguntas | O preço pago quase nunca é a cotação do momento; erraria o preço médio sem ninguém notar |
| Reaproveitar `lancar_transacao` com um campo "ativo" | Lista de ferramentas menor | Mistura gasto e investimento; o modelo já confundia os dois |

### Consequências
- ✅ "Comprei 100 PETR4 a 38", "comprei 0,01 bitcoin pagando 4.100 no total", "recebi 32,40 de dividendos da TAEE11" e "vendi 40 PETR4 a 39,50" viram um cartão e são gravados certo ao confirmar; testado com o qwen2.5:3b real. "Vendi 500 VALE3" sem ter as cotas é recusado antes do cartão, e a IA explica
- ✅ qwen2.5:3b: 94% nas ferramentas (68 de 72), com os 11 casos de operações certos (90% antes das correções no código)
- ✅ Testes: a proposta é aceita pela rota real da carteira; e2e clicando em Confirmar
- ❌ Pergunta de seguimento ("comprei 100 a esse preço", depois de ver a cotação) passou na avaliação, mas depende de o modelo pegar o ativo e o preço da conversa anterior: o código não completa a partir do histórico
- ❌ Uma frase com duas operações ("vendi VALE3 e comprei PETR4") não tem o tipo corrigido pela frase; vale o que o modelo mandar

---

## ADR 029: Senha do app: banco e backups cifrados com SQLCipher

**Status:** ✅ Aceito
**Data:** 2026-12
**Tipo:** 🔒 Segurança

### Contexto
O PIN (ADR 018) protege a tela do app, mas o `stonks_ai.db` fica em texto aberto: quem copia a pasta de dados, o HD, um backup num pendrive ou na nuvem lê tudo com qualquer leitor de SQLite. Havia duas formas de obter a chave: a DPAPI do Windows (transparente, presa ao login do Windows) ou uma senha digitada ao abrir. O Miguel escolheu a **senha própria do app**: protege também contra quem entra no login dele, e um backup abre em outro computador com a senha.

### Decisão
- **SQLCipher** (`sqlcipher3`, gratuito, wheel para Windows) cifra o arquivo inteiro com AES-256. A chave vem da senha pelo PBKDF2-HMAC-SHA512 do próprio SQLCipher (256 mil iterações, sal no arquivo). **A senha não é gravada em lugar nenhum**: fica só na memória enquanto o app está aberto.
- **Opcional**, em Ajustes → Senha do app: definir (com a caixa "Entendo que, se eu esquecer a senha, meus dados e backups não podem ser recuperados"), trocar ou remover. Mínimo de 8 caracteres.
- **App lacrado ao abrir:** se o arquivo não começa com o cabeçalho do SQLite, a API não abre o banco e responde 423 a tudo, exceto status e `POST /api/lock/open`. A tela de bloqueio pede a senha; senha certa abre o banco e roda as tarefas da abertura (tabelas, recorrentes, backup semanal). A espera crescente após erros é a mesma do PIN. O PIN, se houver, continua bloqueando a tela após um tempo sem uso.
- **Cifrar, trocar e remover = copiar e trocar:** `sqlcipher_export` grava uma cópia no formato novo, a cópia é conferida (integridade e linhas de cada tabela) e só então substitui o original. Novas conexões esperam durante a troca.
- **Backups seguem a senha:** saem cifrados com a senha atual. Ao definir, trocar ou remover a senha, os backups que abrem com a senha antiga são convertidos; senão um backup antigo sem senha deixaria tudo exposto. Restaurar um backup de outra senha pede a senha dele (HTTP 428) e o converte para o formato atual.
- **Arquivo corrompido x cifrado:** por fora são iguais (sem cabeçalho, páginas inteiras). `security.db_encrypted` no `config.yaml` diz se uma senha foi definida neste PC; se não foi, a tela de bloqueio avisa que o arquivo pode estar corrompido.
- **Os alertas de preço** na bandeja esperam a senha; abrindo com o Windows, uma notificação pede para abrir o app. O CLI (`stonks ...`) pede a senha no terminal.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Senha do app (escolhida)** | Protege contra cópia dos arquivos e contra quem usa o login do Windows; backup abre em qualquer PC com a senha | Senha esquecida = dados perdidos; uma senha a mais para digitar |
| DPAPI do Windows | Nada a digitar | Quem entra no login do Windows abre tudo; backups só abrem neste PC e nesta conta |
| Criptografar só os backups | Simples | O banco do dia a dia continua aberto no disco |
| BitLocker / Criptografia do dispositivo | Protege o disco todo, gratuito no Windows 11 | Não depende do app, não protege backups copiados para fora, nem existe em todo PC |

### Consequências
- ✅ Sem a senha, o banco e os backups são bytes aleatórios; testado: o `sqlite3` comum responde "file is not a database"
- ✅ Backups convertidos junto; restaurar de outra senha ou de um backup sem senha funciona e mantém o formato atual
- ✅ 10 testes de API novos e um e2e (definir a senha na tela, reiniciar, senha errada, senha certa)
- ❌ **Esquecer a senha = perder os dados.** Não há recuperação, de propósito
- ❌ A cópia sem criptografia apagada ao cifrar pode continuar recuperável no disco por um tempo (o Windows não sobrescreve arquivos apagados). Para isso, a Criptografia do dispositivo/BitLocker
- ❌ Planilhas exportadas (`.xlsx` em Downloads) não são cifradas
- ❌ Com o app aberto, a senha está na memória do processo

---

## ADR 030: Atualização automática pelos releases do GitHub

**Status:** ✅ Aceito
**Data:** 2026-12
**Tipo:** 📦 Distribuição

### Contexto
O Miguel pediu que o executável se atualize ao abrir. Até aqui, cada versão nova exigia baixar e rodar o instalador à mão. O projeto é gratuito: nada de servidor próprio de atualizações nem certificado de assinatura. Os releases já ficam no GitHub, com o instalador anexado.

### Decisão
- **Fonte:** o último release **publicado** de `Miguel-Soares1/stonks-ai2.0` (`/releases/latest`; rascunhos e pré-lançamentos ficam de fora). O instalador anexado tem de se chamar `StonksAI-Setup-<versão>.exe`, com versão maior que a instalada; nunca volta para uma versão anterior.
- **Baixa em segundo plano, instala ao abrir:** ao abrir, o app procura e baixa para `%APPDATA%\StonksAI\atualizacoes`. Na próxima abertura, antes da janela, roda o instalador com `/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /AUTOUPDATE`: só a barra de progresso, sem perguntas. O `[Run]` do `.iss` reabre o app quando vê `/AUTOUPDATE`. Um aviso no topo oferece **Atualizar agora** para quem não quer esperar.
- **Nunca no meio do uso nem no login:** a instalação automática só acontece ao abrir a janela; abrindo com o Windows (`--tray`) o app só baixa.
- **Conferência do arquivo**, já que o app executa algo baixado da internet: só HTTPS e só hosts do GitHub, checados num hook antes de cada requisição (inclusive redirecionamentos para `release-assets.githubusercontent.com`); o tamanho e o SHA-256 (`digest` do asset na API do GitHub) têm de bater ao baixar e de novo antes de executar. Release sem `digest` é recusado.
- **Opcional:** Ajustes → Atualizações (`desktop.auto_update`, ligado por padrão), com "Procurar agora". Desligado rodando pelo código-fonte.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **Baixar em segundo plano, instalar na abertura seguinte (escolhida)** | Não interrompe quem está usando; a abertura demora só o tempo da instalação, uma vez | A versão nova entra uma abertura depois de publicada (ou na hora, pelo botão) |
| Procurar e instalar na mesma abertura, antes da janela | Sempre na última versão | Abrir o app passaria a depender da internet e esperaria o download de ~90 MB |
| Só avisar e abrir a página do release | Simples | Não é atualizar ao abrir; o usuário ainda baixa e instala à mão |
| Framework de atualização (PyUpdater, Squirrel) | Atualizações diferenciais | Projetos parados ou feitos para outros instaladores; mais uma dependência |

### Consequências
- ✅ Testado de ponta a ponta com um instalador de teste (outro AppId): instalou em silêncio e reabriu o app sozinho; o download real do GitHub segue o redirecionamento e confere o SHA-256
- ✅ 20 testes com o GitHub simulado: versão igual ou menor, pré-lançamento, sem SHA-256, host fora do GitHub (bloqueado antes de pedir), arquivo adulterado, download corrompido, offline
- ❌ O instalador não é assinado (certificado pago, ver Descartados no README): quem controlar a conta do GitHub controla o que os apps instalam
- ❌ Quem está na 0.2.0 ou antes precisa instalar a 0.3.0 à mão uma vez
- ❌ Atualização completa (~90 MB) a cada versão, sem diferencial

---

## ADR 031: Windows Hello para desbloquear a tela

**Status:** ✅ Aceito
**Data:** 2026-12
**Tipo:** 🔒 Segurança

### Contexto
Com o PIN (ADR 016), o app pede 4 a 8 números a cada vez que bloqueia. Quem já usa rosto ou digital para entrar no Windows prefere o mesmo no app. A ADR 016 tinha deixado o Windows Hello para depois por causa da API.

### Decisão
- **Opcional, junto do PIN:** Ajustes → Bloqueio por PIN → "Desbloquear com o Windows Hello". Exige um PIN definido, que continua valendo quando o leitor falha; remover o PIN desliga o Hello. Ligar pede uma verificação na hora.
- **Quem confere é o Windows** (`UserConsentVerifier`): o app recebe só "verificado" ou o motivo de não ter sido. O desbloqueio acontece no servidor (`POST /api/lock/unlock-hello`), como o do PIN; a tela não decide nada.
- **Não abre o banco cifrado:** com a senha do app (ADR 029), a abertura continua pedindo a senha. O Hello vale depois, nos bloqueios por tempo sem uso.
- **O diálogo abre sozinho uma vez por bloqueio**, só com a janela em uso: nunca com o app na bandeja, nem depois de "Bloquear agora". Um diálogo por vez.
- **`ctypes` direto no WinRT** (`desktop/hello.py`), pela interface `IUserConsentVerifierInterop`, que prende o diálogo à janela do app. Sem dependência nova.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **`ctypes` (escolhida)** | Nada a instalar nem a incluir no executável | IIDs e posições de método escritos à mão (um teste chama o Windows de verdade) |
| `pywinrt` | Gratuito, mantido, cobre o WinRT todo | Não traz a chamada presa à janela: o `ctypes` seria preciso do mesmo jeito |
| Hello também abrindo o banco cifrado | Não digitar a senha ao abrir | Exigiria guardar a senha no PC, protegida por uma chave do Hello; hoje ela não fica em lugar nenhum |
| Hello sem PIN | Um segredo a menos | Leitor quebrado = trancado fora do app |

### Consequências
- ✅ Desbloqueio com rosto, digital ou PIN do Windows; a espera crescente do PIN não muda
- ❌ O Windows aceita o PIN do Windows no lugar da biometria: quem sabe o PIN deste usuário do Windows desbloqueia o app
- ❌ Como o PIN, protege a tela, não os arquivos
- ❌ O diálogo em si não dá para testar no CI (precisa de uma pessoa): os testes simulam a resposta dele

---

## ADR 032: Relatório do mês em PDF, desenhado com o PyMuPDF

**Status:** ✅ Aceito
**Data:** 2026-12
**Tipo:** 📊 Relatórios

### Contexto
A exportação para Excel (ADR 023) entrega os dados do ano para quem quer mexer neles. Faltava algo para ler, imprimir, guardar ou mostrar a alguém sem abrir o app.

### Decisão
- **Um relatório por mês**, no botão "Relatório em PDF" do Início: receitas, despesas e saldo contra o mês anterior, destaques, despesas por categoria com o limite do orçamento, maiores despesas e os últimos 6 meses. Salvo em Downloads pelas mesmas funções do Excel (`stonks-relatorio-AAAA-MM.pdf`, sem sobrescrever).
- **Números do mesmo lugar que a tela** (`get_month_summary`, `month_insights`, `portfolio.overview`): o PDF não calcula nada por conta própria, e a IA não participa.
- **Contas, metas e carteira só no mês em andamento.** O app não guarda o valor antigo delas; num relatório de março, o saldo de hoje pareceria ser o de março.
- **PyMuPDF** (`stonks_ai/reports_pdf.py`), que já vem no app para ler extratos. É carregado só quando alguém pede um PDF, para não atrasar a abertura.

### Alternativas Consideradas
| Alternativa | Prós | Contras |
|---|---|---|
| **PyMuPDF desenhando direto (escolhida)** | Nada novo a instalar; controle das barras e das quebras de página | Posições calculadas no código |
| PyMuPDF Story (HTML para PDF) | Menos código de layout | CSS limitado: as barras e o alinhamento das tabelas não saem como se espera |
| ReportLab ou fpdf2 | Tabelas prontas | Mais uma dependência no executável |
| Imprimir a tela pela WebView | Reaproveita a tela | Sai com menus, cores do tema e gráficos cortados entre páginas |

### Consequências
- ✅ Cerca de 70 KB por relatório, com texto pesquisável
- ❌ O PDF mostra os valores mesmo com "ocultar valores" ligado e não é cifrado pela senha do app, como as planilhas
- ❌ Emojis do extrato não aparecem (a fonte não os tem)
- ❌ Não há PDF do Imposto de Renda: para declarar, a planilha (ADR 023) é mais útil

---

> Este documento deve ser atualizado sempre que uma nova decisão arquitetural for tomada.  
> Consulte também: [`MEMORY.md`](../MEMORY.md) | [`licoes.md`](../licoes.md)
