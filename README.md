# Base de empresas da ZVM Automações

Arquivos lidos pela tela **Buscar empresas** da ZVM Automações, um por estado, publicados em *Releases*.

- **Fonte:** Receita Federal do Brasil, Dados Abertos do CNPJ. Este repositório não é da Receita Federal nem tem vínculo com ela.
- **O que entra:** estabelecimentos ativos com telefone ou e-mail no cadastro.
- **O que fica fora:** Empresário Individual e MEI, e números no formato de CPF dentro de nomes.
- **Correção de dados:** a correção é feita no cadastro da Receita Federal e chega aqui na atualização seguinte.
- **Remoção:** abra uma *issue* informando só o CNPJ. Ele sai da próxima versão, sem precisar de aprovação.
- **Uso:** telefone público não é autorização para enviar mensagens. Quem usa os dados responde pelo cumprimento da LGPD e das regras do WhatsApp.
- **Atualização:** automática. Todo dia o GitHub confere se a Receita Federal publicou um mês novo; se publicou, prepara, confere e publica aqui. Se algo parecer incompleto, nada é publicado e a versão anterior continua valendo.

Para conferir ou rodar na hora: aba *Actions* › *Atualizar base de empresas* › *Run workflow*.
