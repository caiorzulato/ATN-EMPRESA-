# Boas práticas aplicadas no projeto ATN

Este projeto é Flask/Python + MySQL. O guia recebido estava em Node.js/TypeScript/PostgreSQL, então foi adaptado para a tecnologia real do sistema.

## Itens aplicados

1. `.gitignore` reforçado.
2. `.env.example` criado para variáveis de ambiente.
3. `README.md` profissional atualizado.
4. Validações básicas de entrada adicionadas no `app.py`.
5. Tratamento de erros global para 404, 500 e upload grande.
6. Logs com `logging` e arquivo `logs/atn.log`.
7. Estrutura documentada em camadas para evolução futura.
8. Guia de commits convencionais.
9. Testes básicos com `pytest`.
10. Dockerfile e docker-compose para Flask + MySQL.
11. `.prettierrc` e `.editorconfig`.

## Commits recomendados

- `feat: adiciona módulo de chamados`
- `fix: corrige upload de anexos`
- `docs: melhora documentacao do projeto`
- `refactor: organiza validacoes do sistema`
