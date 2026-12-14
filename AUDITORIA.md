# Sistema de pontuação e auditoria — Buscador de Doramas PT

**Revisão vigente — versão 2026.12.13.2, 8,80/10 na rubrica do projeto.** Foram verificados 47 testes, filtros, estados de falha, lotes de cartões e artes por fonte. As evidências locais ficam em `out/correcoes/`. As seções 1 a 7 registram os critérios do projeto e resultados de versões anteriores.

**Auditoria histórica:** 13/12/2026  
**Regra de aprovação:** nota final estritamente maior que 8,00/10. Uma nota igual a 8,00 reprova.  
**Resultado histórico daquela versão:** **8,70/10 — APROVADO COM RESSALVAS**.

## 1. Rubrica de avaliação

Cada dimensão recebe uma nota proporcional ao seu peso. A avaliação considera evidências no código, testes automatizados e verificações documentadas. Não se concede pontuação por funcionalidade apenas anunciada no README sem implementação verificável.

| Dimensão | Peso máximo | O que é avaliado |
|---|---:|---|
| Design | 2,0 | Hierarquia visual, consistência, responsividade, legibilidade, acessibilidade básica e estados da interface |
| Funcionalidade | 3,0 | Fluxos principais, filtros, tratamento de erros, estabilidade, segurança básica e consistência dos dados |
| Desempenho | 2,0 | Concorrência, cache, uso de memória, custo de renderização e comportamento sob falhas/latência |
| Procura (busca) | 3,0 | Relevância, normalização, tolerância a erros, títulos alternativos, filtros, deduplicação e ordenação |
| **Total** | **10,0** | **Aprovação somente acima de 8,00** |

### Faixas

- **9,00–10,00:** excelente; aprovado.
- **8,01–8,99:** bom; aprovado com possíveis ressalvas.
- **0,00–8,00:** reprovado; exige correções e nova auditoria.

## 2. Resultado por dimensão

| Dimensão | Nota | Máximo | Evidências e justificativa |
|---|---:|---:|---|
| Design | 1,70 | 2,00 | Interface organizada, identidade visual consistente, cartões e filtros claros, layout fluido com grade responsiva e controles com áreas de interação adequadas. Desconto por não haver nesta execução uma nova validação visual em navegador/leitor de tela; o relatório visual anterior (`out/check.json`) também sinaliza subtítulo de 14 px como ponto de atenção em tela estreita. |
| Funcionalidade | 2,60 | 3,00 | API local, consulta paralela a duas fontes, isolamento de falhas por fonte, links Google para Narto-Drama, deduplicação e filtros. Corrigida a atribuição enganosa de gênero em páginas genéricas e reforçada a validação de caminho de arquivos estáticos. Desconto porque a disponibilidade e mudanças de HTML dos sites externos não podem ser garantidas por testes unitários. |
| Desempenho | 1,60 | 2,00 | Consultas concorrentes, cache TTL de 10 minutos, cancelamento de requisições antigas no cliente e limite/expurgo do cache em memória. Desconto porque não foi realizado benchmark de rede real nem medição de Core Web Vitals; a latência dos provedores externos domina o tempo percebido. |
| Procura (busca) | 2,80 | 3,00 | Normalização sem acentos, caixa e pontuação; prioridade para título e aliases; tolerância a erro de uma edição e transposição adjacente; ordenação de dublados; deduplicação; rejeição de correspondências multi-termo fracas. Desconto porque aliases dependem de dados fornecidos pelos coletores e não há índice próprio nem busca semântica. |
| **Total** | **8,70** | **10,00** | **APROVADO — 8,70 > 8,00** |

## 3. Correções aplicadas durante a auditoria

1. **Menos falsos positivos em consultas com várias palavras:** a busca exige correspondência em pelo menos dois terços dos termos quando a consulta contém mais de uma palavra.
2. **Erros de digitação mais naturais:** adicionada tolerância a transposição de letras adjacentes, por exemplo `amro` → `amor`, mantendo o limite de uma edição.
3. **Filtro de gênero mais confiável:** páginas genéricas de descoberta/pesquisa deixam de rotular automaticamente todos os resultados com o gênero selecionado. O gênero só é atribuído como metadado quando a fonte consultada é uma categoria específica.
4. **Cache limitado:** entradas expiradas são removidas e o cache fica limitado a 256 URLs, evitando crescimento sem limite em sessões longas.
5. **Caminho estático mais seguro:** a validação usa relação de caminho (`is_relative_to`) em vez de comparação textual por prefixo.
6. **Regressão coberta:** incluído teste que impede que uma consulta de duas palavras retorne um título que corresponde apenas a uma palavra comum.

## 4. Testes e escopo

- Comando: `python -m unittest discover -s tests -v`
- Resultado após as correções: **17 testes aprovados, 0 falhas**.
- Cobertura exercitada: normalização, detecção de dublagem, ranking, filtros, deduplicação, títulos alternativos, erros de digitação, rejeição de falsos positivos, coletores HTML e endpoints HTTP.
- A auditoria não simulou indisponibilidade real dos sites externos, bloqueios anti-bot, variações futuras do HTML, leitores de tela reais ou carga concorrente de usuários.
- A integração Narto-Drama continua deliberadamente baseada em Google (`site:narto-drama.com`); não tenta contornar proteções do site.

## 5. Pendências recomendadas

- Executar teste manual em navegador nas larguras 320 px, 360 px, tablet e desktop, incluindo estados vazio, erro e carregamento.
- Medir tempo de busca com rede real e registrar percentis (p50/p95), separando tempo de cada provedor.
- Adicionar testes de contrato com amostras HTML atualizadas dos provedores.
- Só anunciar filtros de popularidade/lançamentos como precisos quando os sites de origem fornecerem metadados consistentes.

## 6. Decisão

**APROVADO COM RESSALVAS.** A nota supera o limite estabelecido. A aprovação se refere ao código e aos testes disponíveis nesta auditoria; não representa garantia de disponibilidade contínua dos sites de terceiros nem substitui validação manual em ambiente real.

## 7. Reavaliação do design para desktop

A banca-selo avaliou a página redesenhada em 1280 e 1440 px. A avaliação independente chegou a **8,6/10**, com todos os critérios aplicáveis em 8 ou mais.

| Critério | Nota |
|---|---:|
| Hierarquia visual | 9/10 |
| Legibilidade no desktop | 8/10 |
| Consistência | 9/10 |
| Espaçamento e ritmo | 9/10 |
| Estados e feedback | 10/10 |
| Acessibilidade | 8/10 |
| Identidade visual | 8/10 |
| Desempenho | 8/10 |

Na terceira rodada, o `check.mjs` não impôs tetos. A medição de laboratório em 1440 px registrou LCP de 568 ms, CLS 0 e TBT de 0 ms. Nos estados verificados, o menor contraste medido nos botões principais foi de 9,08:1. A validação também confirmou a ordem de Tab no formulário, uma busca real com capa e os 23 testes automatizados.

- [Antes e depois em 1440 px](out/redesign/compare/home-1440.png)
- [Checagens automáticas](out/redesign/check.json)
- [Contraste e ordem de Tab](out/redesign/contraste-estados.json)

A nota desta seção se aplica à interface desktop. Leitor de tela, controle por voz, INP real e dados de campo ficaram fora da medição.
