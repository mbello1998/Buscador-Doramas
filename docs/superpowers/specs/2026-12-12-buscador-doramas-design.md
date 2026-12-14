# Buscador Unificado de Doramas — Design Spec

## Objetivo e Contexto
Criar um aplicativo web local em `C:\Users\Mbello\Desktop\buscador-doramas` para pesquisar doramas simultaneamente nos três sites usados pelo usuário:
- `https://dramadunyam.com/pt`
- `https://dramatab.com/pt`
- `https://narto-drama.com/`

A busca deve suportar **pesquisa direta** (palavra-chave), **gênero** e **tipo**, **priorizando versões dubladas em português** no topo dos resultados.

## Metas, Não-Metas e Anti-Metas
- **Metas**:
  - Busca paralela em tempo real nos catálogos PT de `dramadunyam.com/pt` e `dramatab.com/pt`.
  - Classificação que coloca títulos marcados como dublados (`Dublado`, `Dobrado`, `PT-BR`, `Dub`) no topo dos resultados.
  - Filtros unificados por **pesquisa direta**, **gênero** (ex: Romance, Ação, Fantasia, Drama, CEO/Bilionário, Vingança, Casamento, etc.) e **tipo** (ex: Todos, Dublados, Doramas Curtos, Séries, Populares/Novos).
  - Suporte ao `narto-drama.com` via **pesquisa direta no Google (`site:narto-drama.com`)** com as palavras-chave, gênero, tipo e `dublado` já preenchidos, além de botão para abrir o site direto no navegador.
  - Interface web local limpa, responsiva e rápida, com cards clicáveis, capa (quando disponível), badge de idioma (`Dublado` vs `Legendado/Outro`), badge do site de origem e ordenação clara.
- **Não-Metas**:
  - Burlar verificações anti-bot/Cloudflare do `narto-drama.com`.
  - Reproduzir vídeos dentro do app local (os cards abrem a página oficial do título no site de origem).
  - Persistência em banco de dados ou sistema de contas.
- **Anti-Metas**:
  - Dependências pesadas ou setup complexo — o usuário deve conseguir abrir com um único comando (`py app.py` ou `iniciar.bat`).

## Restrições Técnicas Descobertas
1. **`dramadunyam.com/pt`**: Endpoints `/api/*` retornam `412 Precondition Failed` fora de sessão de navegador, porém as páginas SSR (`/pt/doramas-curtos-dublados`, `/pt/doramas-curtos`, `/pt/explorar/dobrado`, `/pt/explorar/popular`, `/pt/explorar/novo`, `/pt/genero/<slug>`) respondem `200 OK` com HTML completo contendo títulos, links, capas e tags de dublagem. O conector fará coleta paralela dessas páginas SSR com cache em memória (TTL de 10 min) e filtragem local por palavra-chave/gênero/tipo.
2. **`dramatab.com/pt`**: Páginas SSR Next.js (`/pt/search?q=...`, `/pt/category/<slug>`, `/pt/series`) respondem `200 OK` diretamente com títulos, capas, slugs (incluindo sufixo `dublado`) e paginação.
3. **`narto-drama.com`**: Protegido por desafio anti-bot no carregamento (`Checking your browser...`). Sem burlar a proteção, o conector gera links prontos de **pesquisa no Google** (`https://www.google.com/search?q=site:narto-drama.com+<termos>+dublado`) e link direto para o site, exibidos em um bloco dedicado acima/junto dos resultados.

## Arquitetura e Stack
- **Backend (`server.py`)**: Python 3 padrão (`http.server.ThreadingHTTPServer` + `concurrent.futures.ThreadPoolExecutor` + `urllib.request` + `html.parser`/regex), sem necessidade de instalar pacotes externos.
  - `GET /` → serve `static/index.html` e assets estáticos.
  - `GET /api/search?q=...&genre=...&type=...&dub_only=...` → executa os conectores em paralelo, normaliza os itens (`title`, `url`, `image`, `source`, `is_dubbed`, `genres`, `type`), aplica filtros, ordena (`is_dubbed` primeiro, depois relevância de termo exato/parcial) e retorna JSON + URLs de busca Google para `narto-drama.com`.
  - `GET /api/meta` → retorna lista unificada de gêneros e tipos suportados.
- **Frontend (`static/index.html`, `static/styles.css`, `static/app.js`)**:
  - Barra de pesquisa direta + seletores de **Gênero**, **Tipo** e toggle **"Só Dublados"** (ou priorização automática com destaque visual).
  - Painel de atalho inteligente para **`narto-drama.com`** (botão de busca Google `site:narto-drama.com` com as palavras-chave + filtros selecionados e botão de abrir site).
  - Grade de resultados com badge `DUBLADO` em destaque, selo da fonte (`DramaDunyam` / `DramaTab`), e estados de carregamento/vazio/erro por fonte.
- **Inicialização e Documentação**:
  - `iniciar.bat` para abrir o servidor e o navegador com um clique.
  - `README.md`, `CLAUDE.md` e `AGENTS.md` documentando estrutura, uso e decisões.
