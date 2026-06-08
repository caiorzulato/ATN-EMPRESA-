# ATN Consultoria & Tecnologia

Sistema web desenvolvido em **Python/Flask + MySQL** para simular uma plataforma empresarial com site institucional, área do cliente, painel administrativo, chamados, orçamentos, estoque, financeiro e IA ATN.

## Objetivo

A ATN centraliza informações que normalmente ficam espalhadas em pequenas empresas: solicitações de clientes, suporte técnico, orçamentos, controle de estoque e visão financeira básica. O painel administrativo ajuda o gestor a acompanhar prioridades e tomar decisões com mais organização.

## Tecnologias utilizadas

- Python
- Flask
- MySQL
- HTML5
- CSS3
- JavaScript
- Chart.js
- Docker / Docker Compose
- Pytest

## Funcionalidades

### Site público
- Home institucional
- Página de serviços
- Página de suporte
- Página de contato com salvamento no banco
- Solicitação de orçamento

### Autenticação
- Login
- Cadastro
- Senha mínima de 8 caracteres
- Sessão de usuário
- Separação entre cliente e administrador

### Área do cliente
- Dashboard do cliente
- Abrir chamado
- Acompanhar chamados
- Solicitar orçamento
- Perfil do cliente
- Central de suporte

### Admin
- Dashboard executivo
- Gestão de chamados
- Gestão de clientes
- Gestão de orçamentos
- Estoque inteligente
- Financeiro
- IA ATN
- Usuários
- Configurações do sistema
- Exportação CSV
- Upload de anexos em chamados

## Como executar localmente

### 1. Clone o repositório

```bash
git clone https://github.com/caiorzulato/ATN-EMPRESA-.git
cd ATN-EMPRESA-
```

### 2. Crie o ambiente virtual

```bash
python -m venv venv
```

No Windows:

```bash
venv\Scripts\activate
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

### 4. Configure o ambiente

Copie o arquivo `.env.example` para `.env`:

```bash
copy .env.example .env
```

Preencha as variáveis conforme seu MySQL local.

### 5. Configure o banco

Importe o arquivo:

```text
sql/atn_schema_completo.sql
```

Ou rode o projeto para o sistema tentar ajustar as tabelas automaticamente.

### 6. Execute

```bash
python app.py
```

Acesse:

```text
http://127.0.0.1:5000
```

## Login demo

```text
E-mail: admin@atn.com
Senha: 12345678
```

## Docker

Crie o arquivo `.env` com base no `.env.example` e rode:

```bash
docker compose up --build
```

## Testes

```bash
pytest
```

## Boas práticas aplicadas

- Variáveis de ambiente com `.env.example`
- `.gitignore` reforçado
- Tratamento de erros
- Logs em arquivo
- Validações básicas
- Dockerfile
- Docker Compose
- Testes com Pytest
- Documentação em `docs/`
- Commits convencionais recomendados

## Estrutura

```text
app.py
static/
templates/
sql/
docs/
tests/
requirements.txt
Dockerfile
docker-compose.yml
.env.example
```

## Autor

Projeto acadêmico desenvolvido por Caio Zulato para apresentação da plataforma ATN Consultoria & Tecnologia.
