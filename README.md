# Doramou

Aplicativo web local em **Python 3 padrão** (zero dependências externas) + **HTML/CSS/JS** para pesquisar doramas simultaneamente em múltiplas fontes em português, com prioridade para versões dubladas, filtros por tema/tipo/site, resolução sob demanda de capas e sugestões de episódios relacionados.

---

## 📸 Exemplos da Interface

### Tela Inicial e Filtros
![Tela inicial do buscador](docs/screenshots/tela-inicial.png)
*Interface escura com iluminação em damasco e índigo, tipografia local (Bricolage Grotesque e DM Sans), barra de busca com atalhos (**Em alta**, **Lançamentos**), prévia de pôsteres e seletor de fontes/temas.*

### Resultados da Busca e Episódios Relacionados
![Resultados da busca por "amor"](docs/screenshots/resultados-busca.png)
*Exemplo de busca por `"amor"`: resumo de resultados, grade de **Episódios relacionados** e cartões de catálogo com selo `Dublado PT` e identificação da fonte.*

---

## 🎯 O que o sistema faz

O **Doramou** centraliza a pesquisa de doramas em **4 catálogos** ao mesmo tempo:

1. **DramaDunyam PT** (`https://dramadunyam.com/pt`) — leitura de páginas SSR `/pt/*` (contornando bloqueios de API fora de sessão) com resolução sob demanda das capas originais via `/api/cover/dramadunyam/<slug>`.
2. **DramaTab PT** (`https://dramatab.com/pt`) — leitura de catálogo e categorias públicas com extração de pôsteres e filtragem de controles de paginação.
3. **Narto-Drama** (`https://edge.narto-drama.com`) — consulta paralela via formulário público `/search` e JSON-LD, com suporte a segunda página anunciada.
4. **Dailymotion** — consulta à API pública de vídeos por título ou tema, com complemento automático com `"dublado"` em buscas curtas quando faltam resultados dublados.

### Principais Funcionalidades
- **Busca inteligente (`search_service.py`)**: normaliza acentos e caixa (`normalize_text`), prioriza correspondências no título sobre URL, aceita títulos alternativos e tolera pequenos erros de digitação (1 edição por palavra com ≥ 4 letras).
- **Prioridade para dublados**: ao pesquisar um título, a versão dublada da correspondência exata aparece primeiro. Marcas como `Dublado`, `Dobrado`, `(Dublada)` e `PT-BR` são reconhecidas na ordenação. O selo `Dublado PT` e o filtro **Só dublados** identificam essas versões.
- **Busca paralela com cache (`scrapers.py`)**: consulta as fontes em paralelo via `ThreadPoolExecutor`, com cache em memória (`_CACHE_TTL_SECONDS = 600` — 10 minutos) e compartilhamento de leituras simultâneas.
- **Filtros combináveis**: filtre por **Site** (Todos, DramaDunyam, DramaTab, Narto-Drama, Dailymotion), **Tema** (Renascimento, Segunda chance, CEO & Bilionário, Máfia, Sistema, etc.) e **Tipo** (Todos, Em alta / Populares, Lançamentos).
- **Episódios relacionados**: exibe até 6 links diretos para episódios publicados pelas fontes (ex.: pesquisar `Amor rebelde episódio 3` prioriza o episódio solicitado).
- **Desempenho e resiliência (`server.py`, `static/app.js`)**:
  - Servidor HTTP multi-thread (`127.0.0.1:8765`) com compressão **gzip** e cache HTTP via **ETag**.
  - Cancelamento automático de buscas anteriores no frontend para evitar sobrescrita por respostas atrasadas.
  - Descarte automático de títulos claramente em espanhol.
  - Entrada escalonada dos cartões via `IntersectionObserver` respeitando `prefers-reduced-motion`.

---

## 🗂️ Estrutura do Projeto

```text
buscador-doramas/
├── server.py            # Servidor HTTP multi-thread (127.0.0.1:8765) e endpoints /api/*
├── scrapers.py          # Coletores paralelos (DramaDunyam, DramaTab, Narto-Drama, Dailymotion) + cache
├── search_service.py    # Normalização, ranking, detecção de dublagem, temas e deduplicação
├── iniciar.bat          # Atalho Windows para iniciar o servidor local
├── static/
│   ├── index.html       # Estrutura semântica da interface
│   ├── tokens.css       # Tokens de design (cores, tipografia, espaçamentos)
│   ├── styles.css       # Estilos da interface desktop
│   ├── app.js           # Lógica de busca, filtros, cancelamento e renderização
│   ├── fonts/           # Fontes locais (Bricolage Grotesque e DM Sans)
│   └── posters/         # Pôsteres de prévia da tela inicial
├── tests/               # 63 testes unitários (test_search_service.py, test_scrapers.py, test_server.py)
├── docs/
│   └── screenshots/     # Capturas de tela usadas na documentação
├── AUDITORIA.md         # Rubrica de qualidade e auditoria (nota > 8,00/10)
├── CLAUDE.md            # Documentação técnica para agentes
└── AGENTS.md            # Regras e contexto do projeto
```

---

## 📅 Linha do Tempo do Projeto

- **12/12/2026 — Fundação e MVP**:
  - Criação da estrutura base em Python 3 padrão (`server.py`, `scrapers.py`, `search_service.py`) e `iniciar.bat`.
  - Implementação dos coletores SSR para **DramaDunyam PT** e **DramaTab PT** e criação da suíte inicial em `tests/`.
- **13/12/2026 (Tarde) — Auditoria e Qualidade**:
  - Criação do `.gitignore` e da rubrica `AUDITORIA.md` (Design 2,0; Funcionalidade 3,0; Desempenho 2,0; Procura 3,0 — aprovação > 8,00/10).
- **13/12/2026 (Noite) — Expansão Multi-Fonte e Polimento**:
  - Integração do **Narto-Drama** (busca pública `/search` + JSON-LD + segunda página) e **Dailymotion** (API pública + complemento `"dublado"`).
  - Adição de filtros temáticos unificados, sugestões de episódios relacionados, resolução sob demanda de capas do DramaDunyam, compressão gzip, cache ETag e cancelamento de requisições no frontend.
  - Cobertura de **63 testes unitários** passando (`py -m unittest discover -s tests -v`).
- **13/12/2026 (23:45) — Documentação Visual e Publicação**:
  - Captura de screenshots reais da aplicação em execução e publicação no GitHub.

---

## 🚀 Como Executar

1. Dê um duplo clique em `iniciar.bat` **ou** execute no terminal:
   ```powershell
   py server.py
   ```
2. Acesse `http://127.0.0.1:8765/` no navegador.
3. Para verificar o status e a versão da instância, acesse `http://127.0.0.1:8765/api/meta`.

## Hospedagem gratuita no Render

1. No painel do Render, selecione **New → Blueprint** e conecte o repositório do projeto.
2. Confira se o serviço `doramou` está no plano **Free** e aplique o [Blueprint](render.yaml).
3. Confirme no painel se o Render atribuiu `doramou.onrender.com` e faça uma busca para verificar as quatro fontes.

O Blueprint inicia o servidor com `python server.py`, escuta em `0.0.0.0` na porta fornecida pelo Render e verifica a disponibilidade em `/api/meta`. O plano Free pode levar cerca de um minuto para voltar depois de 15 minutos de inatividade. [Limites do plano Free](https://render.com/docs/free)

### Atualizar a cópia do DramaDunyam

O Render usa o arquivo `data/dramadunyam.json` para as buscas do DramaDunyam. O Doramou mostra a data da cópia no catálogo. A versão local tenta a consulta ao vivo primeiro e usa a cópia se a fonte falhar.

Para atualizar, execute `py exportar_dramadunyam.py` em um ambiente autorizado a consultar a fonte. Uma falha de leitura ou verificação preserva o arquivo anterior. Envie o JSON atualizado à branch conectada ao Render para publicar a nova cópia.

Execute `py exportar_dramadunyam.py --capas --limite-capas 30` para completar as capas em lotes, priorizando os primeiros cartões de cada lista. O navegador carrega as imagens da fonte. Se a fonte limitar as consultas, a atualização para e preserva os endereços já validados. Quando uma capa está indisponível, o cartão exibe o monograma do DramaDunyam.

---

## 🧪 Testes

```powershell
py -m unittest discover -s tests -v
```
*(70 testes unitários cobrem a busca, os coletores, a cópia do DramaDunyam e o servidor.)*
