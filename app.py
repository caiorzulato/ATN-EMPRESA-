import os
import re
import logging
from logging.handlers import RotatingFileHandler
from dotenv import load_dotenv

from flask import Flask, render_template, request, redirect, session, flash, jsonify, Response, send_from_directory
from flask_mysqldb import MySQL
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'atn_sistema_2026')

app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = os.environ.get('MYSQL_PASSWORD', '262102')
app.config['MYSQL_DB'] = 'atn'

mysql = MySQL(app)

UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'uploads', 'chamados')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf', 'doc', 'docx', 'txt'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

SCHEMA_READY = False




def validar_email(email):
    return bool(email and re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email))


def texto_obrigatorio(valor, minimo=2):
    return bool(valor and len(valor.strip()) >= minimo)


@app.errorhandler(404)
def pagina_nao_encontrada(erro):
    logger.warning("Página não encontrada: %s", request.path)
    return render_template('site/index.html'), 404


@app.errorhandler(500)
def erro_interno(erro):
    logger.exception("Erro interno na rota %s", request.path)
    return "Ocorreu um erro interno. Verifique os logs do sistema.", 500


@app.errorhandler(413)
def arquivo_muito_grande(erro):
    flash('Arquivo muito grande. Envie um arquivo menor.', 'erro')
    return redirect(request.referrer or '/')


def arquivo_permitido(nome):
    return '.' in nome and nome.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def admin_required():
    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')
    return None


def csv_response(nome_arquivo, cabecalho, linhas):
    import csv
    from io import StringIO

    saida = StringIO()
    writer = csv.writer(saida, delimiter=';')
    writer.writerow(cabecalho)
    for linha in linhas:
        writer.writerow([str(campo) if campo is not None else '' for campo in linha])

    return Response(
        saida.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename={nome_arquivo}'}
    )


def executar_alter(cur, sql):
    try:
        cur.execute(sql)
    except Exception as erro:
        mensagem = str(erro).lower()
        # Ignora coluna/índice/constraint já existente para não quebrar banco antigo.
        if 'duplicate' not in mensagem and 'already exists' not in mensagem:
            print('Aviso schema ATN:', erro)


def garantir_schema():
    """Atualiza bancos antigos sem apagar dados."""
    global SCHEMA_READY
    if SCHEMA_READY:
        return

    cur = mysql.connection.cursor()

    # Tabelas principais — permite rodar o projeto em banco zerado sem quebrar.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nome VARCHAR(150) NOT NULL,
            empresa VARCHAR(150),
            email VARCHAR(150) NOT NULL UNIQUE,
            senha VARCHAR(255) NOT NULL,
            tipo VARCHAR(20) DEFAULT 'cliente',
            status VARCHAR(20) DEFAULT 'ativo',
            ultimo_login DATETIME NULL,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chamados (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usuario_id INT NOT NULL,
            titulo VARCHAR(180) NOT NULL,
            categoria VARCHAR(80) NOT NULL,
            prioridade VARCHAR(20) DEFAULT 'Média',
            whatsapp VARCHAR(30) NULL,
            descricao TEXT NOT NULL,
            status VARCHAR(30) DEFAULT 'Aberto',
            resposta TEXT NULL,
            anexo VARCHAR(255) NULL,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX(usuario_id)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS orcamentos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usuario_id INT NULL,
            empresa VARCHAR(150),
            nome VARCHAR(150) NOT NULL,
            email VARCHAR(150) NOT NULL,
            whatsapp VARCHAR(30),
            tipo_servico VARCHAR(120),
            descricao TEXT,
            status VARCHAR(30) DEFAULT 'Novo',
            valor DECIMAL(10,2) NULL,
            prazo INT NULL,
            observacao TEXT NULL,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX(usuario_id)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS estoque (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nome VARCHAR(150) NOT NULL,
            categoria VARCHAR(100) NOT NULL,
            quantidade INT DEFAULT 0,
            preco DECIMAL(10,2) DEFAULT 0,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS financeiro (
            id INT AUTO_INCREMENT PRIMARY KEY,
            tipo VARCHAR(20) NOT NULL,
            descricao VARCHAR(180) NOT NULL,
            valor DECIMAL(10,2) NOT NULL,
            categoria VARCHAR(100) NULL,
            data_movimento DATE NULL,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS contatos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nome VARCHAR(150) NOT NULL,
            email VARCHAR(150) NOT NULL,
            telefone VARCHAR(30),
            assunto VARCHAR(180),
            mensagem TEXT NOT NULL,
            status VARCHAR(30) DEFAULT 'Novo',
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS configuracoes_sistema (
            id INT AUTO_INCREMENT PRIMARY KEY,
            empresa VARCHAR(150) DEFAULT 'ATN Consultoria & Tecnologia',
            email_suporte VARCHAR(150) DEFAULT 'suporte@atn.com.br',
            modo VARCHAR(30) DEFAULT 'online',
            atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        INSERT INTO configuracoes_sistema (empresa, email_suporte, modo)
        SELECT 'ATN Consultoria & Tecnologia', 'suporte@atn.com.br', 'online'
        WHERE NOT EXISTS (SELECT 1 FROM configuracoes_sistema)
    """)

    ajustes = [
        "ALTER TABLE chamados ADD COLUMN prioridade VARCHAR(20) DEFAULT 'Média' AFTER categoria",
        "ALTER TABLE chamados ADD COLUMN whatsapp VARCHAR(30) NULL AFTER prioridade",
        "ALTER TABLE chamados ADD COLUMN atualizado_em TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER criado_em",
        "ALTER TABLE chamados ADD COLUMN anexo VARCHAR(255) NULL AFTER resposta",
        "ALTER TABLE usuarios ADD COLUMN status VARCHAR(20) DEFAULT 'ativo' AFTER tipo",
        "ALTER TABLE usuarios ADD COLUMN ultimo_login DATETIME NULL AFTER status",
        "ALTER TABLE financeiro ADD COLUMN categoria VARCHAR(100) NULL AFTER valor",
        "ALTER TABLE financeiro ADD COLUMN data_movimento DATE NULL AFTER categoria",
        "ALTER TABLE orcamentos ADD COLUMN usuario_id INT NULL AFTER id",
        "ALTER TABLE orcamentos ADD COLUMN valor DECIMAL(10,2) NULL AFTER status",
        "ALTER TABLE orcamentos ADD COLUMN prazo INT NULL AFTER valor",
        "ALTER TABLE orcamentos ADD COLUMN observacao TEXT NULL AFTER prazo",
        "ALTER TABLE orcamentos ADD COLUMN atualizado_em TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER criado_em",
    ]
    for ajuste in ajustes:
        executar_alter(cur, ajuste)
    mysql.connection.commit()
    cur.close()
    SCHEMA_READY = True


@app.before_request
def preparar_banco():
    if request.endpoint == 'static':
        return None
    try:
        garantir_schema()
    except Exception as erro:
        print('Aviso: não foi possível validar schema automaticamente:', erro)
    return None





@app.context_processor
def inject_menu_icon():
    icons = {
        'dashboard': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"></rect><rect x="14" y="3" width="7" height="4" rx="1.5"></rect><rect x="14" y="10" width="7" height="11" rx="1.5"></rect><rect x="3" y="13" width="7" height="8" rx="1.5"></rect></svg>',
        'chamados': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>',
        'clientes': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>',
        'orcamentos': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><path d="M14 2v6h6"></path><path d="M8 13h8"></path><path d="M8 17h5"></path></svg>',
        'estoque': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"></path><path d="M3.3 7l8.7 5 8.7-5"></path><path d="M12 22V12"></path></svg>',
        'financeiro': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="1" x2="12" y2="23"></line><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7H14.5a3.5 3.5 0 0 1 0 7H6"></path></svg>',
        'ia': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v1H8a3 3 0 0 0-3 3v1a3 3 0 0 0 3 3h1v1a3 3 0 0 0 3 3 3 3 0 0 0 3-3v-1h1a3 3 0 0 0 3-3V9a3 3 0 0 0-3-3h-1V5a3 3 0 0 0-3-3Z"></path><path d="M9 10h6"></path><path d="M9 14h6"></path></svg>',
        'usuarios': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="8.5" cy="7" r="4"></circle><path d="M20 8v6"></path><path d="M23 11h-6"></path></svg>',
        'configuracoes': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06A1.65 1.65 0 0 0 15 19.4a1.65 1.65 0 0 0-1 .6 1.65 1.65 0 0 0-.4 1V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-.4-1 1.65 1.65 0 0 0-1-.6 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-.6-1 1.65 1.65 0 0 0-1-.4H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1-.4 1.65 1.65 0 0 0 .6-1 1.65 1.65 0 0 0-.33-1.82L4.3 6.32a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-.6 1.65 1.65 0 0 0 .4-1V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 .4 1 1.65 1.65 0 0 0 1 .6 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9c0 .38.14.74.4 1 .26.26.62.4 1 .4H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1 .4c-.26.26-.4.62-.4 1Z"></path></svg>',
        'sair': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path><polyline points="16 17 21 12 16 7"></polyline><line x1="21" y1="12" x2="9" y2="12"></line></svg>',
        'inicio': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"></path><path d="M5 9.5V21h14V9.5"></path></svg>',
        'meus_chamados': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>',
        'abrir_chamado': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><path d="M12 8v8"></path><path d="M8 12h8"></path></svg>',
        'suporte': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8a6 6 0 1 0-12 0v5a2 2 0 0 0 2 2h1v-4H7V8a5 5 0 1 1 10 0v3h-2v4h1a2 2 0 0 0 2-2V8Z"></path><path d="M12 19h4"></path></svg>',
        'perfil': '<svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21a8 8 0 0 0-16 0"></path><circle cx="12" cy="8" r="4"></circle></svg>',
    }
    return {'menu_icon': lambda name: icons.get(name, icons['dashboard'])}

@app.route('/')
def home():
    return render_template('site/index.html')


@app.route('/servicos')
def servicos():
    return render_template('site/servicos.html')


@app.route('/suporte')
def suporte():
    return render_template('site/suporte.html')


@app.route('/contato', methods=['GET', 'POST'])
def contato():
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        email = request.form.get('email', '').strip()
        telefone = request.form.get('telefone', '').strip()
        assunto = request.form.get('assunto', '').strip()
        mensagem = request.form.get('mensagem', '').strip()

        if not texto_obrigatorio(nome) or not validar_email(email) or not texto_obrigatorio(mensagem, 5):
            flash('Preencha nome, e-mail e mensagem para enviar o contato.', 'erro')
            return redirect('/contato')

        cur = mysql.connection.cursor()
        cur.execute("""
            INSERT INTO contatos (nome, email, telefone, assunto, mensagem)
            VALUES (%s, %s, %s, %s, %s)
        """, (nome, email, telefone, assunto, mensagem))
        mysql.connection.commit()
        cur.close()

        logger.info('Contato recebido pelo site: %s <%s>', nome, email)
        flash('Mensagem enviada com sucesso! A equipe ATN retornará em breve.', 'sucesso')
        return redirect('/contato')

    return render_template('site/contato.html')


@app.route('/orcamento', methods=['GET', 'POST'])
def orcamento():

    if request.method == 'POST':

        empresa = request.form['empresa']
        nome = request.form['nome']
        email = request.form['email']
        whatsapp = request.form['whatsapp']
        tipo_servico = request.form['tipo_servico']
        descricao = request.form['descricao']

        cur = mysql.connection.cursor()

        cur.execute("""
            INSERT INTO orcamentos
            (
                empresa,
                nome,
                email,
                whatsapp,
                tipo_servico,
                descricao
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            empresa,
            nome,
            email,
            whatsapp,
            tipo_servico,
            descricao
        ))

        mysql.connection.commit()
        cur.close()

        return render_template(
            'site/orcamento.html',
            sucesso=True
        )

    return render_template(
        'site/orcamento.html',
        sucesso=False
    )


@app.route('/uploads/chamados/<path:filename>')
def baixar_anexo_chamado(filename):
    if 'usuario_id' not in session:
        return redirect('/login')
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form['email']
        senha = request.form['senha']

        cur = mysql.connection.cursor()

        cur.execute("""
            SELECT
                id,
                nome,
                senha,
                tipo,
                COALESCE(status, 'ativo')
            FROM usuarios
            WHERE email = %s
        """, (email,))

        usuario = cur.fetchone()

        if usuario and check_password_hash(usuario[2], senha):

            if usuario[4] != 'ativo':
                cur.close()
                return render_template(
                    'auth/login.html',
                    erro='Usuário desativado. Fale com o administrador.'
                )

            session['usuario_id'] = usuario[0]
            session['usuario_nome'] = usuario[1]
            session['usuario_tipo'] = usuario[3]

            cur.execute("""
                UPDATE usuarios
                SET ultimo_login = NOW()
                WHERE id = %s
            """, (usuario[0],))

            mysql.connection.commit()
            cur.close()

            if usuario[3] == 'admin':
                return redirect('/admin')

            return redirect('/painel')

        cur.close()

        return render_template(
            'auth/login.html',
            erro='E-mail ou senha incorretos!'
        )

    return render_template(
        'auth/login.html',
        erro=None
    )


@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():

    if request.method == 'POST':

        nome = request.form['nome']
        empresa = request.form['empresa']
        email = request.form['email']
        senha = request.form['senha']
        confirmar_senha = request.form['confirmar_senha']

        if senha != confirmar_senha:
            return render_template('auth/cadastro.html', erro='As senhas não conferem.')

        if len(senha) < 8:
            return render_template('auth/cadastro.html', erro='A senha precisa ter no mínimo 8 caracteres.')

        cur = mysql.connection.cursor()

        cur.execute("""
            SELECT id
            FROM usuarios
            WHERE email = %s
        """, (email,))

        if cur.fetchone():
            cur.close()
            return render_template('auth/cadastro.html', erro='E-mail já cadastrado.')

        senha_hash = generate_password_hash(senha)

        cur.execute("""
            INSERT INTO usuarios
            (
                nome,
                empresa,
                email,
                senha
            )
            VALUES (%s, %s, %s, %s)
        """, (
            nome,
            empresa,
            email,
            senha_hash
        ))

        mysql.connection.commit()
        cur.close()

        return redirect('/login')

    return render_template('auth/cadastro.html')



@app.route('/recuperar-senha', methods=['GET', 'POST'])
def recuperar_senha():

    mensagem = None

    if request.method == 'POST':
        email = request.form['email']

        cur = mysql.connection.cursor()

        cur.execute("""
            SELECT id
            FROM usuarios
            WHERE email = %s
        """, (email,))

        usuario = cur.fetchone()
        cur.close()

        mensagem = 'Se esse e-mail estiver cadastrado, a equipe ATN enviará as instruções de recuperação.'

    return render_template(
        'auth/recuperar_senha.html',
        mensagem=mensagem
    )


@app.route('/logout')
def logout():

    session.clear()

    return redirect('/login')


@app.route('/painel')
def painel():

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT id, nome, empresa, email, tipo, COALESCE(status, 'ativo'), ultimo_login, criado_em
        FROM usuarios
        WHERE id = %s
    """, (session['usuario_id'],))
    usuario = cur.fetchone()

    cur.execute("""
        SELECT
            id,
            titulo,
            categoria,
            COALESCE(prioridade, 'Média'),
            status,
            criado_em,
            atualizado_em,
            COALESCE(resposta, ''),
            descricao,
            COALESCE(whatsapp, ''),
            COALESCE(anexo, '')
        FROM chamados
        WHERE usuario_id = %s
        ORDER BY criado_em DESC
    """, (session['usuario_id'],))
    chamados = cur.fetchall()

    cur.execute("""
        SELECT
            id,
            empresa,
            tipo_servico,
            status,
            valor,
            prazo,
            observacao,
            descricao,
            criado_em,
            atualizado_em
        FROM orcamentos
        WHERE usuario_id = %s OR email = %s
        ORDER BY criado_em DESC
    """, (session['usuario_id'], usuario[3] if usuario else ''))
    orcamentos = cur.fetchall()

    cur.close()

    stats = {
        'total_chamados': len(chamados),
        'abertos': sum(1 for item in chamados if item[4] == 'Aberto'),
        'andamento': sum(1 for item in chamados if item[4] == 'Em andamento'),
        'finalizados': sum(1 for item in chamados if item[4] == 'Finalizado'),
        'orcamentos': len(orcamentos),
        'orcamentos_pendentes': sum(1 for item in orcamentos if item[3] in ('Novo', 'Em análise')),
    }

    chamados_recentes = chamados[:5]
    orcamentos_recentes = orcamentos[:4]

    return render_template(
        'cliente/painel.html',
        usuario=usuario,
        chamados=chamados,
        orcamentos=orcamentos,
        stats=stats,
        chamados_recentes=chamados_recentes,
        orcamentos_recentes=orcamentos_recentes
    )


@app.route('/cliente/chamados')
def cliente_chamados():

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT
            id,
            titulo,
            categoria,
            COALESCE(prioridade, 'Média'),
            status,
            criado_em,
            atualizado_em,
            COALESCE(resposta, ''),
            descricao,
            COALESCE(whatsapp, ''),
            COALESCE(anexo, '')
        FROM chamados
        WHERE usuario_id = %s
        ORDER BY criado_em DESC
    """, (session['usuario_id'],))
    chamados = cur.fetchall()
    cur.close()

    return render_template('cliente/chamados.html', chamados=chamados)


@app.route('/cliente/chamado/<int:id>')
def cliente_chamado_detalhe(id):

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT
            id,
            titulo,
            categoria,
            COALESCE(prioridade, 'Média'),
            status,
            criado_em,
            atualizado_em,
            COALESCE(resposta, ''),
            descricao,
            COALESCE(whatsapp, ''),
            COALESCE(anexo, '')
        FROM chamados
        WHERE id = %s AND usuario_id = %s
    """, (id, session['usuario_id']))
    chamado = cur.fetchone()
    cur.close()

    if not chamado:
        flash('Chamado não encontrado.', 'erro')
        return redirect('/cliente/chamados')

    return render_template('cliente/chamado_detalhe.html', chamado=chamado)


@app.route('/abrir-chamado', methods=['GET', 'POST'])
def abrir_chamado():

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    if request.method == 'POST':

        titulo = request.form['titulo'].strip()
        categoria = request.form['categoria']
        prioridade = request.form.get('prioridade', 'Média')
        whatsapp = request.form.get('whatsapp', '')
        descricao = request.form['descricao'].strip()

        nome_anexo = None
        arquivo = request.files.get('anexo')
        if arquivo and arquivo.filename:
            if arquivo_permitido(arquivo.filename):
                nome_original = secure_filename(arquivo.filename)
                nome_anexo = f"chamado_{session['usuario_id']}_{int(__import__('time').time())}_{nome_original}"
                arquivo.save(os.path.join(app.config['UPLOAD_FOLDER'], nome_anexo))
            else:
                flash('Tipo de anexo não permitido. Use PNG, JPG, PDF, DOC, DOCX ou TXT.', 'erro')
                return redirect('/abrir-chamado')

        cur = mysql.connection.cursor()

        cur.execute("""
            INSERT INTO chamados
            (
                usuario_id,
                titulo,
                categoria,
                prioridade,
                whatsapp,
                descricao,
                anexo
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            session['usuario_id'],
            titulo,
            categoria,
            prioridade,
            whatsapp,
            descricao,
            nome_anexo
        ))

        mysql.connection.commit()
        chamado_id = cur.lastrowid
        cur.close()

        flash('Chamado aberto com sucesso! Acompanhe o atendimento por aqui.', 'sucesso')
        return redirect(f'/cliente/chamado/{chamado_id}')

    return render_template('cliente/abrir_chamado.html')


@app.route('/cliente/orcamento', methods=['GET', 'POST'])
def cliente_orcamento():

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT id, nome, empresa, email, ultimo_login
        FROM usuarios
        WHERE id = %s
    """, (session['usuario_id'],))
    usuario = cur.fetchone()

    if request.method == 'POST':

        empresa = request.form.get('empresa', '')
        nome = request.form['nome']
        email = request.form['email']
        whatsapp = request.form.get('whatsapp', '')
        tipo_servico = request.form['tipo_servico']
        descricao = request.form['descricao']

        cur.execute("""
            INSERT INTO orcamentos
            (
                usuario_id,
                empresa,
                nome,
                email,
                whatsapp,
                tipo_servico,
                descricao
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            session['usuario_id'],
            empresa,
            nome,
            email,
            whatsapp,
            tipo_servico,
            descricao
        ))

        mysql.connection.commit()
        orcamento_id = cur.lastrowid
        cur.close()

        flash('Orçamento solicitado com sucesso! Nossa equipe analisará sua solicitação.', 'sucesso')
        return redirect(f'/cliente/orcamento/{orcamento_id}')

    cur.execute("""
        SELECT
            id,
            empresa,
            tipo_servico,
            status,
            valor,
            prazo,
            observacao,
            descricao,
            criado_em,
            atualizado_em
        FROM orcamentos
        WHERE usuario_id = %s OR email = %s
        ORDER BY criado_em DESC
    """, (session['usuario_id'], usuario[3] if usuario else ''))
    orcamentos = cur.fetchall()

    cur.close()

    return render_template(
        'cliente/orcamento.html',
        usuario=usuario,
        orcamentos=orcamentos
    )


@app.route('/cliente/orcamento/<int:id>')
def cliente_orcamento_detalhe(id):

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    cur = mysql.connection.cursor()
    cur.execute("SELECT email FROM usuarios WHERE id = %s", (session['usuario_id'],))
    usuario = cur.fetchone()

    cur.execute("""
        SELECT
            id,
            empresa,
            nome,
            email,
            whatsapp,
            tipo_servico,
            descricao,
            status,
            valor,
            prazo,
            observacao,
            criado_em,
            atualizado_em
        FROM orcamentos
        WHERE id = %s AND (usuario_id = %s OR email = %s)
    """, (id, session['usuario_id'], usuario[0] if usuario else ''))
    orcamento = cur.fetchone()
    cur.close()

    if not orcamento:
        flash('Orçamento não encontrado.', 'erro')
        return redirect('/cliente/orcamento')

    return render_template('cliente/orcamento_detalhe.html', orcamento=orcamento)


@app.route('/cliente/suporte')
def cliente_suporte():

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    return render_template('cliente/suporte.html')


@app.route('/cliente/perfil', methods=['GET', 'POST'])
def cliente_perfil():

    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'cliente':
        return redirect('/admin')

    cur = mysql.connection.cursor()

    if request.method == 'POST':
        form_type = request.form.get('form_type', 'dados')

        if form_type == 'senha':
            senha_atual = request.form.get('senha_atual', '').strip()
            senha = request.form.get('senha', '').strip()
            confirmar = request.form.get('confirmar_senha', '').strip()

            cur.execute("SELECT senha FROM usuarios WHERE id = %s", (session['usuario_id'],))
            usuario_senha = cur.fetchone()

            if not usuario_senha or not check_password_hash(usuario_senha[0], senha_atual):
                flash('A senha atual informada está incorreta.', 'erro')
            elif len(senha) < 8:
                flash('A nova senha precisa ter no mínimo 8 caracteres.', 'erro')
            elif senha != confirmar:
                flash('A confirmação da nova senha não confere.', 'erro')
            else:
                senha_hash = generate_password_hash(senha)
                cur.execute("UPDATE usuarios SET senha = %s WHERE id = %s", (senha_hash, session['usuario_id']))
                mysql.connection.commit()
                flash('Senha atualizada com sucesso.', 'sucesso')
        else:
            nome = request.form['nome'].strip()
            empresa = request.form.get('empresa', '').strip()
            email = request.form['email'].strip()

            cur.execute("SELECT id FROM usuarios WHERE email = %s AND id <> %s", (email, session['usuario_id']))
            if cur.fetchone():
                flash('Esse e-mail já está em uso por outro usuário.', 'erro')
            else:
                cur.execute(
                    """
                    UPDATE usuarios
                    SET nome = %s, empresa = %s, email = %s
                    WHERE id = %s
                    """,
                    (nome, empresa, email, session['usuario_id'])
                )
                mysql.connection.commit()
                session['usuario_nome'] = nome
                flash('Perfil atualizado com sucesso.', 'sucesso')

    cur.execute(
        """
        SELECT id, nome, empresa, email, tipo, COALESCE(status, 'ativo'), ultimo_login, criado_em
        FROM usuarios
        WHERE id = %s
        """,
        (session['usuario_id'],)
    )
    usuario = cur.fetchone()
    cur.close()

    return render_template('cliente/perfil.html', usuario=usuario)


@app.route('/painel/orcamentos', methods=['GET', 'POST'])
def cliente_orcamentos_atalho():
    return redirect('/cliente/orcamento')


def admin_required():
    if 'usuario_id' not in session:
        return redirect('/login')
    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')
    return None


def montar_contexto_ia():
    cur = mysql.connection.cursor()

    cur.execute("SELECT COUNT(*) FROM usuarios WHERE tipo = 'cliente'")
    total_clientes = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM chamados")
    total_chamados = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM chamados WHERE status = 'Aberto'")
    chamados_abertos = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM chamados WHERE status = 'Em andamento'")
    chamados_andamento = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM chamados WHERE status = 'Finalizado'")
    chamados_finalizados = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM orcamentos")
    total_orcamentos = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM orcamentos WHERE status IN ('Novo', 'Em análise')")
    orcamentos_pendentes = cur.fetchone()[0]

    cur.execute("SELECT COALESCE(SUM(valor), 0) FROM financeiro WHERE tipo = 'entrada'")
    entradas = cur.fetchone()[0]

    cur.execute("SELECT COALESCE(SUM(valor), 0) FROM financeiro WHERE tipo = 'saida'")
    saidas = cur.fetchone()[0]

    cur.execute("SELECT COALESCE(SUM(quantidade), 0) FROM estoque")
    itens_estoque = cur.fetchone()[0]

    cur.execute("""
        SELECT categoria, COUNT(*)
        FROM chamados
        GROUP BY categoria
        ORDER BY COUNT(*) DESC
        LIMIT 1
    """)
    categoria_top = cur.fetchone()

    cur.execute("""
        SELECT tipo_servico, COUNT(*)
        FROM orcamentos
        GROUP BY tipo_servico
        ORDER BY COUNT(*) DESC
        LIMIT 1
    """)
    servico_top = cur.fetchone()

    cur.close()

    saldo = entradas - saidas

    return {
        'total_clientes': total_clientes,
        'total_chamados': total_chamados,
        'chamados_abertos': chamados_abertos,
        'chamados_andamento': chamados_andamento,
        'chamados_finalizados': chamados_finalizados,
        'total_orcamentos': total_orcamentos,
        'orcamentos_pendentes': orcamentos_pendentes,
        'entradas': float(entradas),
        'saidas': float(saidas),
        'saldo': float(saldo),
        'itens_estoque': itens_estoque,
        'categoria_top': categoria_top[0] if categoria_top else 'Sem dados',
        'servico_top': servico_top[0] if servico_top else 'Sem dados'
    }


def responder_ia(pergunta):
    pergunta_limpa = (pergunta or '').strip()
    texto = pergunta_limpa.lower()
    contexto = montar_contexto_ia()

    if not pergunta_limpa:
        return 'Digite uma pergunta para que eu possa ajudar.'

    if any(palavra in texto for palavra in ['cliente', 'clientes', 'cadastrado']):
        return f"Atualmente existem {contexto['total_clientes']} clientes cadastrados. Uma boa ação é acompanhar chamados e orçamentos desses clientes para priorizar atendimento comercial."

    if any(palavra in texto for palavra in ['chamado', 'chamados', 'suporte', 'ticket']):
        return f"O sistema possui {contexto['total_chamados']} chamados: {contexto['chamados_abertos']} abertos, {contexto['chamados_andamento']} em andamento e {contexto['chamados_finalizados']} finalizados. A categoria com mais registros é: {contexto['categoria_top']}."

    if any(palavra in texto for palavra in ['orçamento', 'orcamento', 'orçamentos', 'orcamentos', 'proposta']):
        return f"Existem {contexto['total_orcamentos']} orçamentos no sistema, sendo {contexto['orcamentos_pendentes']} ainda pendentes ou em análise. O serviço mais solicitado é: {contexto['servico_top']}."

    if any(palavra in texto for palavra in ['financeiro', 'dinheiro', 'saldo', 'entrada', 'saida', 'saída', 'receita']):
        return f"Resumo financeiro: entradas de R$ {contexto['entradas']:.2f}, saídas de R$ {contexto['saidas']:.2f} e saldo atual de R$ {contexto['saldo']:.2f}."

    if any(palavra in texto for palavra in ['estoque', 'produto', 'produtos', 'item', 'itens']):
        return (
            f"O estoque possui {contexto['itens_estoque']} unidades cadastradas. "
            "Minha análise: o ideal é revisar produtos com quantidade baixa, separar itens críticos e manter preço atualizado para calcular valor parado em estoque. "
            "Para apresentação, mostre que a ATN não só cadastra produto: ela ajuda o gestor a enxergar risco, custo e prioridade."
        )

    if any(palavra in texto for palavra in ['prioridade', 'priorizar', 'urgente', 'fazer agora', 'recomendação', 'recomendacao']):
        return f"Minha recomendação: priorize os {contexto['chamados_abertos']} chamados abertos e os {contexto['orcamentos_pendentes']} orçamentos pendentes. Isso reduz atraso no suporte e aumenta chance de venda."

    if any(palavra in texto for palavra in ['resumo executivo', 'resumo do dia', 'gestor', 'diretor', 'hoje']):
        return (
            f"Resumo executivo da ATN: existem {contexto['total_clientes']} clientes cadastrados, "
            f"{contexto['chamados_abertos']} chamados abertos, {contexto['orcamentos_pendentes']} orçamentos pendentes "
            f"e saldo financeiro de R$ {contexto['saldo']:.2f}. "
            "A prioridade do gestor deve ser resolver chamados em aberto, revisar estoque baixo e responder orçamentos em análise."
        )

    if any(palavra in texto for palavra in ['apresentação', 'apresentacao', 'faculdade', 'competição', 'competicao', 'explicar', 'defender']):
        return (
            "Para apresentar a ATN, destaque o diferencial: ela integra site institucional, área do cliente, chamados, orçamento, estoque, financeiro e IA em uma única plataforma. "
            "Enquanto outros projetos focam em uma função, a ATN mostra fluxo completo: cliente solicita, admin gerencia, estoque apoia, financeiro acompanha e a IA resume prioridades."
        )

    return (
        "Posso te ajudar com clientes, chamados, orçamentos, estoque e financeiro. "
        f"Resumo rápido: {contexto['total_clientes']} clientes, {contexto['chamados_abertos']} chamados abertos, "
        f"{contexto['orcamentos_pendentes']} orçamentos pendentes e saldo financeiro de R$ {contexto['saldo']:.2f}."
    )

@app.route('/admin')
def admin():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT COUNT(*)
        FROM usuarios
        WHERE tipo = 'cliente'
    """)
    total_clientes = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM chamados
    """)
    total_chamados = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM chamados
        WHERE status = 'Aberto'
    """)
    chamados_abertos = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM orcamentos
    """)
    total_orcamentos = cur.fetchone()[0]

    cur.execute("""
        SELECT status, COUNT(*)
        FROM chamados
        GROUP BY status
    """)
    chamados_status = cur.fetchall()

    cur.execute("""
        SELECT tipo_servico, COUNT(*)
        FROM orcamentos
        GROUP BY tipo_servico
        ORDER BY COUNT(*) DESC
        LIMIT 6
    """)
    orcamentos_servico = cur.fetchall()

    cur.execute("""
        SELECT DATE_FORMAT(criado_em, '%d/%m') AS dia, COUNT(*)
        FROM chamados
        WHERE criado_em >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
        GROUP BY DATE(criado_em), DATE_FORMAT(criado_em, '%d/%m')
        ORDER BY DATE(criado_em)
    """)
    chamados_por_dia = cur.fetchall()

    cur.execute("""
        SELECT
            chamados.id,
            usuarios.nome,
            chamados.titulo,
            chamados.categoria,
            chamados.status,
            chamados.criado_em
        FROM chamados
        JOIN usuarios
            ON chamados.usuario_id = usuarios.id
        ORDER BY chamados.criado_em DESC
        LIMIT 5
    """)
    chamados_recentes = cur.fetchall()

    cur.execute("""
        SELECT
            id,
            empresa,
            nome,
            tipo_servico,
            status,
            criado_em
        FROM orcamentos
        ORDER BY criado_em DESC
        LIMIT 5
    """)
    orcamentos_recentes = cur.fetchall()

    cur.execute("""
        SELECT COUNT(*)
        FROM orcamentos
        WHERE status IN ('Novo', 'Em análise')
    """)
    orcamentos_pendentes = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM chamados
        WHERE prioridade IN ('Alta', 'Urgente') AND status <> 'Finalizado'
    """)
    chamados_urgentes = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM estoque
        WHERE quantidade <= 5
    """)
    estoque_baixo = cur.fetchone()[0]

    cur.execute("""
        SELECT COALESCE(SUM(valor), 0)
        FROM financeiro
        WHERE tipo = 'entrada'
    """)
    entradas = cur.fetchone()[0]

    cur.execute("""
        SELECT COALESCE(SUM(valor), 0)
        FROM financeiro
        WHERE tipo = 'saida'
    """)
    saidas = cur.fetchone()[0]

    saldo = float(entradas or 0) - float(saidas or 0)

    prioridade_ia = 'Operação estável. Continue acompanhando chamados, orçamentos e estoque.'
    if chamados_urgentes > 0:
        prioridade_ia = f'Responder {chamados_urgentes} chamado(s) urgente(s) antes de abrir novas demandas.'
    elif estoque_baixo > 0:
        prioridade_ia = f'Revisar {estoque_baixo} produto(s) em baixa no estoque antes de aprovar novos serviços.'
    elif orcamentos_pendentes > 0:
        prioridade_ia = f'Dar retorno para {orcamentos_pendentes} orçamento(s) pendente(s) para aumentar chance de venda.'

    cur.close()

    return render_template(
        'admin/dashboard.html',
        total_clientes=total_clientes,
        total_chamados=total_chamados,
        chamados_abertos=chamados_abertos,
        total_orcamentos=total_orcamentos,
        chamados_status=chamados_status,
        orcamentos_servico=orcamentos_servico,
        chamados_por_dia=chamados_por_dia,
        chamados_recentes=chamados_recentes,
        orcamentos_recentes=orcamentos_recentes,
        orcamentos_pendentes=orcamentos_pendentes,
        chamados_urgentes=chamados_urgentes,
        estoque_baixo=estoque_baixo,
        saldo=saldo,
        prioridade_ia=prioridade_ia
    )



@app.route('/admin/chamados/exportar')
def exportar_chamados():
    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT chamados.id, usuarios.nome, chamados.titulo, chamados.categoria,
               COALESCE(chamados.prioridade, 'Média'), chamados.status, chamados.criado_em
        FROM chamados
        JOIN usuarios ON chamados.usuario_id = usuarios.id
        ORDER BY chamados.criado_em DESC
    """)
    linhas = cur.fetchall()
    cur.close()
    return csv_response('chamados_atn.csv', ['ID', 'Cliente', 'Titulo', 'Categoria', 'Prioridade', 'Status', 'Abertura'], linhas)


@app.route('/admin/clientes/exportar')
def exportar_clientes():
    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT id, nome, empresa, email, tipo, COALESCE(status, 'ativo'), criado_em
        FROM usuarios
        WHERE tipo = 'cliente'
        ORDER BY criado_em DESC
    """)
    linhas = cur.fetchall()
    cur.close()
    return csv_response('clientes_atn.csv', ['ID', 'Nome', 'Empresa', 'Email', 'Tipo', 'Status', 'Cadastro'], linhas)


@app.route('/admin/orcamentos/exportar')
def exportar_orcamentos():
    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT id, empresa, nome, email, whatsapp, tipo_servico, status, valor, prazo, criado_em
        FROM orcamentos
        ORDER BY criado_em DESC
    """)
    linhas = cur.fetchall()
    cur.close()
    return csv_response('orcamentos_atn.csv', ['ID', 'Empresa', 'Nome', 'Email', 'WhatsApp', 'Servico', 'Status', 'Valor', 'Prazo', 'Cadastro'], linhas)


@app.route('/admin/clientes/novo', methods=['GET', 'POST'])
def admin_novo_cliente():
    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        empresa = request.form.get('empresa', '').strip()
        email = request.form.get('email', '').strip().lower()
        senha = request.form.get('senha', '').strip()

        if not texto_obrigatorio(nome) or not validar_email(email) or len(senha) < 8:
            flash('Informe nome, e-mail e senha com no mínimo 8 caracteres.', 'erro')
            return redirect('/admin/clientes/novo')

        cur = mysql.connection.cursor()
        try:
            cur.execute("""
                INSERT INTO usuarios (nome, empresa, email, senha, tipo, status)
                VALUES (%s, %s, %s, %s, 'cliente', 'ativo')
            """, (nome, empresa, email, generate_password_hash(senha)))
            mysql.connection.commit()
            flash('Cliente cadastrado com sucesso.', 'sucesso')
            return redirect('/admin/clientes')
        except Exception as erro:
            mysql.connection.rollback()
            flash('Não foi possível cadastrar o cliente. Verifique se o e-mail já existe.', 'erro')
            return redirect('/admin/clientes/novo')
        finally:
            cur.close()

    return render_template('admin/novo_cliente.html')


@app.route('/admin/chamados/novo', methods=['GET', 'POST'])
def admin_novo_chamado():
    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    cur = mysql.connection.cursor()

    if request.method == 'POST':
        usuario_id = request.form.get('usuario_id')
        titulo = request.form.get('titulo', '').strip()
        categoria = request.form.get('categoria', '').strip()
        prioridade = request.form.get('prioridade', 'Média')
        descricao = request.form.get('descricao', '').strip()
        whatsapp = request.form.get('whatsapp', '').strip()

        if not usuario_id or not texto_obrigatorio(titulo) or not texto_obrigatorio(categoria) or not texto_obrigatorio(descricao, 5):
            flash('Preencha cliente, título, categoria e descrição.', 'erro')
            return redirect('/admin/chamados/novo')

        cur.execute("""
            INSERT INTO chamados (usuario_id, titulo, categoria, prioridade, whatsapp, descricao)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (usuario_id, titulo, categoria, prioridade, whatsapp, descricao))
        mysql.connection.commit()
        cur.close()
        flash('Chamado criado pelo admin com sucesso.', 'sucesso')
        return redirect('/admin/chamados')

    cur.execute("""
        SELECT id, nome, empresa, email
        FROM usuarios
        WHERE tipo = 'cliente' AND COALESCE(status, 'ativo') = 'ativo'
        ORDER BY nome
    """)
    clientes = cur.fetchall()
    cur.close()
    return render_template('admin/novo_chamado.html', clientes=clientes)


@app.route('/admin/orcamentos/novo', methods=['GET', 'POST'])
def admin_novo_orcamento():
    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    if request.method == 'POST':
        empresa = request.form.get('empresa', '').strip()
        nome = request.form.get('nome', '').strip()
        email = request.form.get('email', '').strip()
        whatsapp = request.form.get('whatsapp', '').strip()
        tipo_servico = request.form.get('tipo_servico', '').strip()
        descricao = request.form.get('descricao', '').strip()
        valor = request.form.get('valor') or None
        prazo = request.form.get('prazo') or None

        if not nome or not email or not tipo_servico:
            flash('Preencha nome, e-mail e tipo de serviço.', 'erro')
            return redirect('/admin/orcamentos/novo')

        cur = mysql.connection.cursor()
        cur.execute("""
            INSERT INTO orcamentos (empresa, nome, email, whatsapp, tipo_servico, descricao, status, valor, prazo)
            VALUES (%s, %s, %s, %s, %s, %s, 'Novo', %s, %s)
        """, (empresa, nome, email, whatsapp, tipo_servico, descricao, valor, prazo))
        mysql.connection.commit()
        cur.close()
        flash('Orçamento criado com sucesso.', 'sucesso')
        return redirect('/admin/orcamentos')

    return render_template('admin/novo_orcamento.html')


@app.route('/admin/clientes')
def admin_clientes():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT
            usuarios.id,
            usuarios.nome,
            usuarios.empresa,
            usuarios.email,
            usuarios.tipo,
            usuarios.criado_em,
            COUNT(chamados.id)
        FROM usuarios
        LEFT JOIN chamados
            ON chamados.usuario_id = usuarios.id
        WHERE usuarios.tipo = 'cliente'
        GROUP BY usuarios.id
        ORDER BY usuarios.criado_em DESC
    """)

    clientes = cur.fetchall()

    cur.close()

    return render_template(
        'admin/clientes.html',
        clientes=clientes
    )


@app.route('/admin/chamados')
def admin_chamados():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    status_filtro = request.args.get('status', '').strip()
    sql = """
        SELECT
            chamados.id,
            usuarios.nome,
            chamados.titulo,
            chamados.categoria,
            COALESCE(chamados.prioridade, 'Média'),
            chamados.status,
            chamados.criado_em,
            chamados.descricao,
            chamados.resposta,
            COALESCE(chamados.whatsapp, ''),
            chamados.atualizado_em,
            COALESCE(chamados.anexo, '')
        FROM chamados
        JOIN usuarios
            ON chamados.usuario_id = usuarios.id
    """
    params = []
    if status_filtro:
        sql += " WHERE chamados.status = %s"
        params.append(status_filtro)
    sql += " ORDER BY chamados.criado_em DESC"
    cur.execute(sql, params)

    chamados = cur.fetchall()

    cur.close()

    return render_template(
        'admin/chamados.html',
        chamados=chamados
    )


@app.route('/admin/chamado/<int:id>/status', methods=['POST'])
def atualizar_status_chamado(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    status = request.form['status']
    resposta = request.form.get('resposta', '').strip()

    cur = mysql.connection.cursor()

    if resposta:
        cur.execute("""
            UPDATE chamados
            SET
                status = %s,
                resposta = %s,
                atualizado_em = NOW()
            WHERE id = %s
        """, (
            status,
            resposta,
            id
        ))
    else:
        cur.execute("""
            UPDATE chamados
            SET
                status = %s,
                atualizado_em = NOW()
            WHERE id = %s
        """, (
            status,
            id
        ))

    mysql.connection.commit()
    cur.close()

    flash('Chamado atualizado com sucesso.', 'sucesso')
    return redirect('/admin/chamados')


@app.route('/admin/chamado/<int:id>/excluir', methods=['POST'])
def excluir_chamado(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        DELETE FROM chamados
        WHERE id = %s
    """, (id,))

    mysql.connection.commit()
    cur.close()

    return redirect('/admin/chamados')


@app.route('/admin/orcamentos')
def admin_orcamentos():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    status_filtro = request.args.get('status', '').strip()
    sql = """
        SELECT
            id,
            empresa,
            nome,
            email,
            whatsapp,
            tipo_servico,
            status,
            criado_em,
            valor,
            prazo,
            observacao
        FROM orcamentos
    """
    params = []
    if status_filtro:
        sql += " WHERE status = %s"
        params.append(status_filtro)
    sql += " ORDER BY criado_em DESC"
    cur.execute(sql, params)

    orcamentos = cur.fetchall()

    cur.close()

    return render_template(
        'admin/orcamentos.html',
        orcamentos=orcamentos
    )


@app.route('/admin/orcamento/<int:id>/status', methods=['POST'])
def atualizar_status_orcamento(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    status = request.form.get('status')
    valor = request.form.get('valor')
    prazo = request.form.get('prazo')
    observacao = request.form.get('observacao')

    cur = mysql.connection.cursor()

    if valor is None and prazo is None and observacao is None:
        cur.execute("""
            UPDATE orcamentos
            SET status = %s
            WHERE id = %s
        """, (
            status,
            id
        ))
    else:
        cur.execute("""
            UPDATE orcamentos
            SET
                status = %s,
                valor = %s,
                prazo = %s,
                observacao = %s
            WHERE id = %s
        """, (
            status,
            valor,
            prazo,
            observacao,
            id
        ))

    mysql.connection.commit()
    cur.close()

    return redirect('/admin/orcamentos')



@app.route('/admin/orcamento/<int:id>')
def admin_orcamento_detalhes(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT
            id,
            empresa,
            nome,
            email,
            whatsapp,
            tipo_servico,
            status,
            criado_em,
            valor,
            prazo,
            observacao,
            descricao
        FROM orcamentos
        WHERE id = %s
    """, (id,))

    orcamento = cur.fetchone()

    cur.close()

    return render_template(
        'admin/orcamento_detalhes.html',
        orcamento=orcamento
    )


@app.route('/admin/orcamento/<int:id>/excluir', methods=['POST'])
def excluir_orcamento(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        DELETE FROM orcamentos
        WHERE id = %s
    """, (id,))

    mysql.connection.commit()
    cur.close()

    flash('Orçamento excluído com sucesso.', 'erro')
    return redirect('/admin/orcamentos')

@app.route('/admin/estoque')
def admin_estoque():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT
            id,
            nome,
            categoria,
            quantidade,
            preco
        FROM estoque
        ORDER BY id DESC
    """)

    produtos = cur.fetchall()

    cur.close()

    total_produtos = len(produtos)
    total_unidades = sum(int(produto[3] or 0) for produto in produtos)
    total_valor = sum(float(produto[3] or 0) * float(produto[4] or 0) for produto in produtos)
    categorias = len(set((produto[2] or 'Sem categoria') for produto in produtos))
    estoque_baixo = sum(1 for produto in produtos if int(produto[3] or 0) <= 5)
    estoque_critico = sum(1 for produto in produtos if int(produto[3] or 0) <= 2)
    produtos_alerta = [produto for produto in produtos if int(produto[3] or 0) <= 5][:6]

    return render_template(
        'admin/estoque.html',
        produtos=produtos,
        total_produtos=total_produtos,
        total_unidades=total_unidades,
        total_valor=total_valor,
        categorias=categorias,
        estoque_baixo=estoque_baixo,
        estoque_critico=estoque_critico,
        produtos_alerta=produtos_alerta
    )


@app.route('/admin/estoque/adicionar', methods=['POST'])
def adicionar_produto():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    nome = request.form['nome']
    categoria = request.form['categoria']
    quantidade = request.form['quantidade']
    preco = request.form['preco']

    cur = mysql.connection.cursor()

    cur.execute("""
        INSERT INTO estoque
        (
            nome,
            categoria,
            quantidade,
            preco
        )
        VALUES (%s, %s, %s, %s)
    """, (
        nome,
        categoria,
        quantidade,
        preco
    ))

    mysql.connection.commit()
    cur.close()

    return redirect('/admin/estoque')


@app.route('/admin/estoque/<int:id>/editar', methods=['POST'])
def editar_produto(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    nome = request.form['nome']
    categoria = request.form['categoria']
    quantidade = request.form['quantidade']
    preco = request.form['preco']

    cur = mysql.connection.cursor()

    cur.execute("""
        UPDATE estoque
        SET
            nome = %s,
            categoria = %s,
            quantidade = %s,
            preco = %s
        WHERE id = %s
    """, (
        nome,
        categoria,
        quantidade,
        preco,
        id
    ))

    mysql.connection.commit()
    cur.close()

    return redirect('/admin/estoque')


@app.route('/admin/estoque/<int:id>/excluir', methods=['POST'])
def excluir_produto(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        DELETE FROM estoque
        WHERE id = %s
    """, (id,))

    mysql.connection.commit()
    cur.close()

    return redirect('/admin/estoque')


@app.route('/admin/usuarios')
def admin_usuarios():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT
            id,
            nome,
            empresa,
            email,
            tipo,
            COALESCE(status, 'ativo'),
            ultimo_login
        FROM usuarios
        ORDER BY id DESC
    """)

    usuarios = cur.fetchall()

    cur.close()

    return render_template(
        'admin/usuarios.html',
        usuarios=usuarios
    )


@app.route('/admin/usuario/<int:id>/atualizar', methods=['POST'])
def atualizar_usuario(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    nome = request.form['nome']
    empresa = request.form.get('empresa', '')
    email = request.form['email']
    tipo = request.form['tipo']
    status = request.form['status']

    cur = mysql.connection.cursor()

    cur.execute("""
        UPDATE usuarios
        SET
            nome = %s,
            empresa = %s,
            email = %s,
            tipo = %s,
            status = %s
        WHERE id = %s
    """, (
        nome,
        empresa,
        email,
        tipo,
        status,
        id
    ))

    mysql.connection.commit()
    cur.close()

    return redirect('/admin/usuarios')





@app.route('/admin/usuario/<int:id>/excluir', methods=['POST'])
def excluir_usuario(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    if session.get('usuario_id') == id:
        return "Você não pode excluir o próprio usuário logado."

    cur = mysql.connection.cursor()

    cur.execute("""
        UPDATE usuarios
        SET status = 'inativo'
        WHERE id = %s
    """, (id,))

    mysql.connection.commit()
    cur.close()

    flash('Usuário marcado como inativo com sucesso.', 'sucesso')
    return redirect('/admin/usuarios')



@app.route('/admin/financeiro', methods=['GET', 'POST'])
def admin_financeiro():

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    if request.method == 'POST':

        tipo = request.form['tipo']
        descricao = request.form['descricao']
        valor = request.form['valor']

        cur.execute("""
            INSERT INTO financeiro
            (
                tipo,
                descricao,
                valor
            )
            VALUES (%s, %s, %s)
        """, (
            tipo,
            descricao,
            valor
        ))

        mysql.connection.commit()

        flash(
            'Lançamento financeiro cadastrado com sucesso!',
            'sucesso'
        )

    cur.execute("""
        SELECT
            id,
            tipo,
            descricao,
            valor,
            criado_em
        FROM financeiro
        ORDER BY criado_em DESC
    """)

    movimentacoes = cur.fetchall()

    cur.execute("""
        SELECT COALESCE(SUM(valor),0)
        FROM financeiro
        WHERE tipo = 'entrada'
    """)
    entradas = cur.fetchone()[0]

    cur.execute("""
        SELECT COALESCE(SUM(valor),0)
        FROM financeiro
        WHERE tipo = 'saida'
    """)
    saidas = cur.fetchone()[0]

    saldo = entradas - saidas

    cur.close()

    return render_template(
        'admin/financeiro.html',
        movimentacoes=movimentacoes,
        entradas=entradas,
        saidas=saidas,
        saldo=saldo
    )


@app.route('/admin/financeiro/<int:id>/editar', methods=['POST'])
def editar_financeiro(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    tipo = request.form['tipo']
    descricao = request.form['descricao']
    valor = request.form['valor']

    cur = mysql.connection.cursor()

    cur.execute("""
        UPDATE financeiro
        SET
            tipo = %s,
            descricao = %s,
            valor = %s
        WHERE id = %s
    """, (
        tipo,
        descricao,
        valor,
        id
    ))

    mysql.connection.commit()

    flash(
        'Movimentação atualizada com sucesso!',
        'info'
    )

    cur.close()

    return redirect('/admin/financeiro')


@app.route('/admin/financeiro/<int:id>/excluir', methods=['POST'])
def excluir_financeiro(id):

    if 'usuario_id' not in session:
        return redirect('/login')

    if session.get('usuario_tipo') != 'admin':
        return redirect('/painel')

    cur = mysql.connection.cursor()

    cur.execute("""
        DELETE FROM financeiro
        WHERE id = %s
    """, (id,))

    mysql.connection.commit()

    flash(
        'Movimentação excluída com sucesso!',
        'erro'
    )

    cur.close()

    return redirect('/admin/financeiro')





@app.route('/admin/ia')
def admin_ia():

    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    contexto = montar_contexto_ia()
    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT status, COUNT(*)
        FROM chamados
        GROUP BY status
        ORDER BY COUNT(*) DESC
    """)
    chamados_status = cur.fetchall()

    cur.execute("""
        SELECT status, COUNT(*)
        FROM orcamentos
        GROUP BY status
        ORDER BY COUNT(*) DESC
    """)
    orcamentos_status = cur.fetchall()

    cur.execute("""
        SELECT tipo_servico, COUNT(*)
        FROM orcamentos
        GROUP BY tipo_servico
        ORDER BY COUNT(*) DESC
        LIMIT 8
    """)
    servicos_mais_pedidos = cur.fetchall()

    cur.execute("""
        SELECT DATE_FORMAT(criado_em, '%d/%m') AS dia, COUNT(*)
        FROM orcamentos
        WHERE criado_em >= DATE_SUB(CURDATE(), INTERVAL 14 DAY)
        GROUP BY DATE(criado_em), DATE_FORMAT(criado_em, '%d/%m')
        ORDER BY DATE(criado_em)
    """)
    orcamentos_por_dia = cur.fetchall()

    cur.execute("""
        SELECT DATE_FORMAT(criado_em, '%d/%m') AS dia, COUNT(*)
        FROM chamados
        WHERE criado_em >= DATE_SUB(CURDATE(), INTERVAL 14 DAY)
        GROUP BY DATE(criado_em), DATE_FORMAT(criado_em, '%d/%m')
        ORDER BY DATE(criado_em)
    """)
    chamados_por_dia = cur.fetchall()

    cur.close()

    taxa_pendencia = 0
    if contexto['total_orcamentos']:
        taxa_pendencia = round((contexto['orcamentos_pendentes'] / contexto['total_orcamentos']) * 100, 1)

    return render_template(
        'admin/ia.html',
        contexto=contexto,
        chamados_status=chamados_status,
        orcamentos_status=orcamentos_status,
        servicos_mais_pedidos=servicos_mais_pedidos,
        orcamentos_por_dia=orcamentos_por_dia,
        chamados_por_dia=chamados_por_dia,
        taxa_pendencia=taxa_pendencia
    )


@app.route('/admin/ia/perguntar', methods=['POST'])
def admin_ia_perguntar():

    if 'usuario_id' not in session or session.get('usuario_tipo') != 'admin':
        return jsonify({'resposta': 'Acesso negado. Faça login como administrador.'}), 403

    dados = request.get_json(silent=True) or {}
    pergunta = dados.get('pergunta', '')
    resposta = responder_ia(pergunta)

    return jsonify({'resposta': resposta})


@app.route('/admin/configuracoes', methods=['GET', 'POST'])
def admin_configuracoes():

    bloqueio = admin_required()
    if bloqueio:
        return bloqueio

    cur = mysql.connection.cursor()
    mensagem = None

    if request.method == 'POST':
        empresa = request.form.get('empresa', 'ATN Consultoria & Tecnologia').strip()
        email = request.form.get('email', 'suporte@atn.com.br').strip()
        modo = request.form.get('modo', 'online').strip()

        cur.execute("""
            UPDATE configuracoes_sistema
            SET empresa = %s, email_suporte = %s, modo = %s
            WHERE id = (SELECT id FROM (SELECT id FROM configuracoes_sistema ORDER BY id LIMIT 1) AS cfg)
        """, (empresa, email, modo))
        mysql.connection.commit()
        mensagem = 'Configurações salvas com sucesso.'

    cur.execute("""
        SELECT empresa, email_suporte, modo, atualizado_em
        FROM configuracoes_sistema
        ORDER BY id
        LIMIT 1
    """)
    configuracao = cur.fetchone()
    cur.close()

    return render_template(
        'admin/configuracoes.html',
        mensagem=mensagem,
        configuracao=configuracao
    )




if __name__ == '__main__':
    app.run(debug=True)