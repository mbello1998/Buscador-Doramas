# CLAUDE.md — Doramou

## Estado Atual (2026-12-12)
Projeto criado em `C:\Users\Mbello\Desktop\buscador-doramas` usando apenas Python 3 padrão (sem dependências externas) + HTML/CSS/JS.

### Arquitetura
- `search_service.py` normaliza texto (`normalize_text`), detecta marcas de dublagem (`is_dubbed_text`), mapeia gêneros e tipos (`GENRE_OPTIONS`, `TYPE_OPTIONS`) e gera links de busca do Narto-Drama e do Google (`build_narto_links`). A ordenação (`rank_and_filter`) prioriza títulos e aliases exatos, com a versão dublada à frente, e tolera pequenos erros de digitação nas correspondências parciais.
- `scrapers.py`: coletores SSR em paralelo (`fetch_dramadunyam`, `fetch_dramatab`) com cache em memória (`_CACHE_TTL_SECONDS = 600`) e compartilhamento de leituras simultâneas. `search_all_sources` informa falhas totais, parciais e filtros sem dados por fonte.
  - Nota técnica: `/api/*` do DramaDunyam retorna `412 Precondition Failed` fora de sessão de navegador, por isso o coletor lê as páginas SSR `/pt/*`.
  - Narto-Drama usa o formulário público `/search` em `edge.narto-drama.com`. O coletor lê os títulos e capas do JSON-LD público em paralelo com as outras fontes. `/narto/search` redireciona o navegador para o site ou para o Google.
  - Dailymotion consulta a listagem pública de vídeos por título e abre cada resultado no site de origem. Em buscas de até duas palavras, complementa com “dublado” quando faltam correspondências dubladas. Usa a indicação de dublagem do título e fica disponível com todos os tipos.
- `server.py` e `iniciar.bat`: servidor HTTP multi-thread (`127.0.0.1:8765`), endpoints `/api/meta`, `/api/search` e `/api/cover/dramadunyam/<slug>`. As capas originais do DramaDunyam são resolvidas sob demanda via metadados da página do título e reaproveitam o cache HTML.
- `render.yaml` configura o Web Service no Render Free. O serviço escuta em `0.0.0.0` na porta fornecida pelo Render e usa `/api/meta` para verificar a disponibilidade.
- `exportar_dramadunyam.py` atualiza `data/dramadunyam.json` com metadados autorizados das listagens geral, populares e lançamentos. O Render lê a cópia com `DRAMADUNYAM_SNAPSHOT_ONLY=1`. A execução local usa a cópia como alternativa à falha total da consulta ao vivo.
- A opção `--capas` acrescenta à cópia os endereços originais de capa encontrados nas páginas das séries do DramaDunyam. O navegador abre as imagens diretamente da fonte.
- `static/app.js`: cancela buscas anteriores, troca os resultados ao selecionar outro catálogo e oferece ações para limpar filtros ou tentar novamente nos estados vazio e de erro.
- O cabeçalho do Doramou usa `static/doramou-mark.png` com o nome em Bricolage Grotesque. O favicon usa o mesmo monograma em `static/favicon.png`.
- `static/tokens.css`, `static/styles.css`, `static/index.html`, `static/app.js`: interface desenvolvida e auditada para desktop, com fundo escuro, iluminação de damasco e índigo, botão lima e tipografia local Bricolage Grotesque e DM Sans. Os títulos dos cartões e sugestões ocupam duas linhas, com o título original disponível na dica de texto. Pôsteres e espaços reservados usam proporção 2:3. O envio da busca foca o catálogo e a entrada escalonada dos resultados usa `IntersectionObserver`. Atalhos acompanham o filtro de tipo, e avisos parciais exibem a contagem de páginas afetadas quando disponível. As animações respeitam movimento reduzido. As respostas JSON e os arquivos de texto usam gzip quando aceito. Os arquivos estáticos usam cache HTTP com ETag. Conexões encerradas pelo navegador não geram nova resposta nem traceback de envio.
- O seletor de Site limita a consulta no backend. A lista descarta títulos claramente espanhóis. Cada cartão abre a página do título no site de origem.
- Os temas e atalhos ficam em `search_service.py` e são publicados por `/api/meta`. DramaDünyam, DramaTab e Narto-Drama usam suas categorias ou tags públicas quando há correspondência. O Dailymotion usa o título do vídeo.
- `tests/`: testes unitários (`test_search_service.py`, `test_scrapers.py`, `test_server.py`), incluindo filtros temáticos, busca no Dailymotion, paginação, resolução de capas e sugestões de episódios com links publicados pelas fontes.

### Comandos
- Rodar app: `py server.py` (ou `iniciar.bat`)
- Rodar testes: `py -m unittest discover -s tests -v`

## Auditoria e qualidade
- Rubrica de qualidade e auditoria: `AUDITORIA.md` (Design 2,0; Funcionalidade 3,0; Desempenho 2,0; Procura 3,0).
- Aprovação somente com nota estritamente maior que 8,00/10.

## Histórico Recente (2026-12-13)
- `README.md` atualizado com descrição detalhada, linha do tempo do projeto e capturas de tela reais em `docs/screenshots/` (`tela-inicial.png` e `resultados-busca.png`).
- Repositório inicializado e publicado no GitHub (`mbello1998/buscador-doramas`).
