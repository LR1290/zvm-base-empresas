# Base de empresas da ZVM Automações

Arquivos lidos pela tela **Buscar empresas** da ZVM Automações, publicados em *Releases*: um por estado do Brasil e um por país do resto do mundo.

## Brasil

- **Fonte:** Receita Federal do Brasil, Dados Abertos do CNPJ. Este repositório não é da Receita Federal nem tem vínculo com ela.
- **O que entra:** estabelecimentos ativos com telefone ou e-mail no cadastro.
- **O que fica fora:** Empresário Individual e MEI, e números no formato de CPF dentro de nomes.
- **Correção de dados:** a correção é feita no cadastro da Receita Federal e chega aqui na atualização seguinte.
- **Remoção:** abra uma *issue* informando só o CNPJ. Ele sai da próxima versão, sem precisar de aprovação.
- **Uso:** telefone público não é autorização para enviar mensagens. Quem usa os dados responde pelo cumprimento da LGPD e das regras do WhatsApp.
- **Atualização:** automática. Todo dia o GitHub confere se a Receita Federal publicou um mês novo; se publicou, prepara, confere e publica aqui. Se algo parecer incompleto, nada é publicado e a versão anterior continua valendo.

Para conferir ou rodar na hora: aba *Actions* › *Atualizar base de empresas* › *Run workflow*.

## Outros países

- **Fonte:** [Overture Maps Foundation](https://overturemaps.org), tema *Places*, dados abertos. Este repositório não tem vínculo com ela.
- **O que entra:** lugares abertos com telefone ou e-mail. Os que aparecem em poucas fontes vão marcados como "menos confirmada".
- **O que fica fora:** lugares fechados, repartições públicas, parques, praias, estacionamentos, caixas eletrônicos, monumentos, transporte, polícia, cassinos e locais para adultos.
- **Mudanças feitas aqui:** nomes de ramos reunidos em 152 tipos, telefones conferidos e postos no formato internacional, cidades agrupadas por estado ou região, repetições retiradas.
- **Remoção:** abra uma *issue* informando só o telefone ou o e-mail que deve sair. Ele sai da próxima versão, sem precisar de aprovação.
- **Uso:** dado aberto não é autorização para enviar mensagens. Quem usa responde pela lei de proteção de dados do país (como o RGPD na União Europeia) e pelas regras do WhatsApp.
- **Atualização:** automática. Toda semana o GitHub confere se há um mês novo. Se algo parecer incompleto, nada é publicado.

### Créditos e licenças

- Dados de lugares: © Overture Maps Foundation e quem contribui com ela. Meta, Microsoft, BrightQuery, Uberall, PinMeTo, Krick, DAC, Birdeye, RenderSEO e OpenTravel sob [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/); Foursquare sob [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) (Copyright 2024 Foursquare Labs, Inc.); AllThePlaces sob [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Detalhes em [docs.overturemaps.org/attribution](https://docs.overturemaps.org/attribution/).
- Divisas de países e regiões: [Natural Earth](https://www.naturalearthdata.com), domínio público.

Para conferir ou rodar na hora: aba *Actions* › *Base mundial de empresas* › *Run workflow*.
