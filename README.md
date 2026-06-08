# ATN Consultoria & Tecnologia

Projeto final com site institucional, área do cliente, painel administrativo, chamados, orçamentos, estoque, financeiro e IA ATN.

## O que foi melhorado

- Site público padronizado e responsivo.
- Login/cadastro com validação visual e senha mínima de 8 caracteres.
- Área do cliente transformada em mini portal: início, chamados, detalhes, orçamento, suporte e perfil.
- Admin padronizado com cards, tabelas, botões e IA ATN unificada.
- MySQL revisado com campos de prioridade, WhatsApp, atualização de chamados e vínculo de orçamentos ao usuário.
- Projeto limpo sem `__pycache__`, CSS duplicado antigo e tela duplicada da IA.

## Como rodar

1. Importe o banco `atn.sql` no MySQL.
2. Instale as dependências:

```bash
pip install -r requirements.txt
```

3. Rode o Flask:

```bash
python app.py
```

4. Acesse:

```text
http://127.0.0.1:5000
```

## Tornar um usuário admin

Depois de cadastrar um usuário pelo site, execute no MySQL:

```sql
UPDATE usuarios SET tipo = 'admin' WHERE email = 'seu_email@exemplo.com';
```
