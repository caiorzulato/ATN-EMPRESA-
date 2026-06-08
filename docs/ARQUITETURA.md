# Arquitetura sugerida para evolução

O projeto ainda está centralizado em `app.py`, o que facilita a apresentação acadêmica. Para evolução profissional, a estrutura recomendada é:

```text
src/
├── config/          # configurações e variáveis de ambiente
├── controllers/     # rotas Flask
├── services/        # regras de negócio
├── repositories/    # consultas SQL
├── validators/      # validações de entrada
├── utils/           # funções auxiliares
└── app.py           # inicialização
```

A migração deve ser gradual para não quebrar o projeto antes da entrega.
