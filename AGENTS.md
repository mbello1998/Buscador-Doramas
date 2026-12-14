# AGENTS.md — Doramou

## Inicialização

- Projeto desktop local em Python (biblioteca padrão), HTML, CSS e JavaScript.
- Abrir com `iniciar.bat` ou rodar `py server.py` na raiz. Endereço padrão [http://127.0.0.1:8765/](http://127.0.0.1:8765/). A variável `PORT` altera a porta. `/api/meta` informa versão e porta.
- Se a porta estiver ocupada, identificar a instância anterior antes de reiniciar. A porta 8766 foi temporária durante as correções.
- Manter execução direta e zero dependências externas no Python.
- Para teste hospedado no Render Free, usar `render.yaml` com `HOST=0.0.0.0`, `PORT` fornecida pela plataforma e verificação em `/api/meta`.
- No Render, `DRAMADUNYAM_SNAPSHOT_ONLY=1` usa a cópia autorizada em `data/dramadunyam.json`. Atualizar com `py exportar_dramadunyam.py` em um ambiente autorizado. Preservar a cópia anterior se a exportação falhar.

## Busca e experiência

- O botão Buscar reúne DramaDunyam, DramaTab, Narto-Drama e Dailymotion. Trocar o seletor Site preserva o termo e atualiza os resultados automaticamente. Cada cartão abre o título na fonte original.
- Consultar o Dailymotion por título pela API pública. Em buscas de até duas palavras sem dublados relevantes, consultar também o termo com “dublado” e acrescentar os vídeos dublados que correspondem ao termo original. Cada cartão representa um vídeo. Usar miniatura vertical quando disponível e preservar as proporções das miniaturas horizontais.
- Manter o player interno e os botões de busca externa fora da interface, conforme decisão do usuário. As integrações existentes da API têm compatibilidade com versões anteriores.
- Usar páginas públicas do Narto-Drama e respeitar verificações anti-bot e restrições de incorporação das fontes.
- Agrupar os filtros em temas e oferecer os atalhos publicados em `/api/meta`. Usar categorias e tags públicas verificadas, preservar as combinações com site, tipo, título e dublagem e validar por palavras do título quando a classificação da fonte for mais ampla ou estiver ausente.
- Priorizar títulos, aceitar aliases quando disponíveis e usar somente o slug relevante da URL. A tolerância é de até uma edição por palavra com quatro ou mais caracteres. Testar falsos positivos.
- Na busca por título, ordenar correspondências exatas de títulos ou aliases antes das parciais. Ignorar marcas de dublagem nas pontas ao verificar a correspondência exata de uma versão dublada e colocá-la primeiro.
- Respeitar os limites de paginação anunciados pelas fontes. Sugerir episódios a partir dos links publicados na página da série ou da numeração explícita no título do vídeo do Dailymotion, mantendo os filtros e priorizando o episódio solicitado.
- Usar palavras inteiras nos filtros de gênero, salvo radicais deliberados. Diferenciar marca de dublagem, idioma do áudio e ausência de metadados. A busca filtra títulos identificáveis como espanhóis e preserva casos ambíguos.
- Exibir Populares e Lançamentos com as listagens correspondentes do DramaDunyam. Sinalizar quando uma fonte não fornece o tipo selecionado.
- Diferenciar lista vazia, falha total e resultado parcial. Tratar desconexões durante o envio como cancelamentos. Reservar HTTP 500 para falhas inesperadas na API local.
- Mostrar a data da cópia quando a busca usar metadados salvos do DramaDunyam. Os cartões abrem a série na fonte e carregam a capa original registrada por `py exportar_dramadunyam.py --capas`; usar o monograma quando a imagem faltar ou falhar.

## Interface e capas

- Usar o símbolo D com triângulo de reprodução e o nome Doramou no cabeçalho. O favicon usa o mesmo símbolo.

- Limitar o trabalho de interface à versão desktop. Manter a identidade índigo e lima em `static/tokens.css`, as capas verticais 2:3 e a navegação por teclado. Os atalhos de gênero devem ficar inteiros mesmo ao receber foco em 1024 px.
- Manter fundo escuro, luz de damasco e índigo baseada nos pôsteres originais e ação principal em lima. Usar Bricolage Grotesque nos títulos e DM Sans nos controles e textos, com arquivos locais. Títulos de cartões e sugestões ocupam duas linhas e preservam o nome completo no elemento e na dica de texto.
- Sincronizar **Em alta** e **Lançamentos** com o filtro **Tipo**. Em resultados parciais, exibir o número de páginas que falharam quando a API informa esse dado. Respeitar movimento reduzido na entrada dos pôsteres, na espera e nas interações.
- Ao enviar a busca principal, focar o título do catálogo. Na chegada dos resultados e nos lotes adicionais, animar os primeiros 12 cartões quando entrarem na área visível. Reservar cartões 2:3 durante o carregamento.
- Preservar o pôster original e mostrar o selo da fonte sobre ele. Quando faltar ou falhar uma imagem, usar a arte com o monograma e as cores da fonte (DD, DT, ND ou DM). Resolver as capas do DramaDunyam sob demanda.
- Renderizar os cartões em lotes de 30. Preservar carregamento, vazio, avisos de fontes, recuperação dos filtros e erro. Cancelar requisições obsoletas no navegador. O fade respeita a preferência por movimento reduzido.

## Verificação e referências

- Backend: executar `py -m unittest discover -s tests -v`. JavaScript: executar `node --check static/app.js`. Cobrir regressões específicas com testes.
- Alterações de interface passam pela `banca-selo-design` antes da entrega. Auditar as telas desktop afetadas em 1024, 1280 e 1440 px. Exigir notas 8+ e registrar tabela e antes/depois.
- A rubrica do projeto está em [AUDITORIA.md](AUDITORIA.md). Pesos de Design 2,0, Funcionalidade 3,0, Desempenho 2,0 e Procura 3,0. Aprovação acima de 8,00/10.
- Referência da versão `2026.12.13.2`: 47 testes passaram, a rubrica do projeto chegou a 8,80/10 e os critérios de design avaliados ficaram em 8–9. O scanner técnico não reconheceu a suíte `unittest`; a execução manual confirmou os testes.
- Evidências locais em `out/revisao-sistema/` e `out/correcoes/`. Atualizar o [README](README.md), o [CLAUDE.md](CLAUDE.md) e este arquivo quando uma mudança afetar as instruções ou o comportamento documentado.
