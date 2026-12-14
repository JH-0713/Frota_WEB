from datetime import datetime
from flask import Flask, jsonify, request, render_template, redirect, url_for, flash, g
from routes import *
import os
from functools import wraps
from base64 import b64encode
from io import BytesIO

from matplotlib.figure import Figure

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv("SECRET_KEY")
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


def grafico_png(figura):
    with BytesIO() as arquivo:
        figura.savefig(arquivo, format="png", dpi=120)
        return b64encode(arquivo.getvalue()).decode("ascii")


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):

        if not session.get("access_token"):
            flash(
                "Você precisa estar logado",
                "danger"
            )

            return redirect(url_for("login"))

        try:

            dados, status = get_oficer()

            if status == 401:
                session.clear()

                flash(
                    "Sessão inválida ou expirada",
                    "danger"
                )

                return redirect(url_for("login"))

            if status != 200:
                return "Erro ao validar sessão", 503

            g.usuario = dados

        except requests.exceptions.RequestException:

            return "API indisponível", 503

        return f(*args, **kwargs)

    return decorated_function


def role_required(papel_exigido):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            if g.usuario.get("papel") != papel_exigido:
                flash(
                    "Você não possui permissão",
                    "danger"
                )

                return redirect(url_for("login"))

            return f(*args, **kwargs)

        return decorated_function

    return decorator


def formatar_data(data):
    data = datetime.strptime(data, "%a, %d %b %Y %H:%M:%S GMT")
    return data.strftime("%d/%m/%Y")

def consultar_pendencias(var_checklists):
    # Consulta as falhas e as ordens existentes
    var_falhas, status = get_falhas()
    var_servicos = get_servicos()
    pendencias = {}

    if status != 200 or not isinstance(var_falhas, list) or not isinstance(var_servicos, list):
        flash("Não foi possível consultar as pendências", "warning")
        return pendencias, False

    falhas_cadastradas = []

    # Identifica as falhas que possuem ordens ativas
    for i in var_servicos:
        if i['status_os'] in ['solicitada', 'aceita', 'andamento']:
            falhas_cadastradas.append(i['falha']['id_falha'])

    # Separa as falhas disponíveis para solicitação
    for check in var_checklists:
        id_check = check['id_checklist']
        pendencias[id_check] = []

        for i in var_falhas:
            if (
                    i['viatura']['id_viatura'] == check['viatura']['id_viatura']
                    and i['checklist']['id_checklist'] <= id_check
                    and i['status_falha'] == 'pendente'
                    and i['id_falha'] not in falhas_cadastradas
            ):

                pendencias[id_check].append(i)

    return pendencias, True

def formatar_servicos(var_servicos, var_ordem_itens, var_itens):
    # Define os nomes dos problemas
    nomes_problemas = {
        'nivel_oleo': 'Nível do óleo',
        'status_pneu': 'Condição dos pneus',
        'giroflex': 'Giroflex',
        'sirene': 'Sirene',
        'radio': 'Rádio',
        'kit_emergencia': 'Kit de emergência',
        'relatorio_problema': 'Relatório de problemas'
    }

    # Define os nomes dos status
    nomes_status = {
        'solicitada': 'Solicitada',
        'aceita': 'Aceita',
        'andamento': 'Em andamento',
        'concluida': 'Concluída',
        'cancelada': 'Cancelada'
    }

    # Define os nomes das categorias
    nomes_categorias = {
        'motor': 'Motor',
        'cambio': 'Câmbio',
        'embreagem': 'Embreagem',
        'freio': 'Sistema de freios',
        'suspensao': 'Suspensão',
        'direcao': 'Sistema de direção',
        'bateria': 'Bateria e sistema elétrico',
        'injecao_eletronica': 'Injeção eletrônica',
        'iluminacao': 'Iluminação',
        'ar_condicionado': 'Ar-condicionado',
        'arrefecimento': 'Sistema de arrefecimento',
        'alimentacao': 'Sistema de alimentação de combustível',
        'pneus': 'Pneus e rodas',
        'sinalizacao_policial': 'Sinalização policial',
        'radiocomunicacao': 'Radiocomunicação',
        'kit_emergencia': 'Kit de emergência',
        'carroceria': 'Carroceria e acabamento',
        'vidros': 'Vidros e limpadores',
        'escapamento': 'Sistema de escapamento'
    }

    itens_por_ordem = {}
    categorias_itens = {}

    # Organiza os itens de cada ordem
    for i in var_ordem_itens:

        id_ordem = i['ordem']['id_ordem']
        item = i['item']

        categoria = item['categoria'].lower().replace('-', '_')

        item['nome_categoria'] = nomes_categorias.get(
            categoria, categoria.replace('_', ' ').capitalize()
        )

        if id_ordem not in itens_por_ordem:
            itens_por_ordem[id_ordem] = []

        itens_por_ordem[id_ordem].append(item)

    # Formata as informações das ordens de serviço
    for o in var_servicos:

        o['data_abertura'] = formatar_data(o['data_abertura'])

        if o['data_fechamento']:
            o['data_fechamento'] = formatar_data(o['data_fechamento'])

        o['nome_status'] = nomes_status.get(
            o['status_os'], o['status_os']
        )

        problema = o['falha']['problema']

        o['nome_problema'] = nomes_problemas.get(problema, problema)
        o['descricao_problema'] = o['falha']['checklist'][problema]

    # Formata os itens e organiza as categorias do filtro
    for item in var_itens:

        categoria = item['categoria'].lower().replace('-', '_')

        nome_categoria = nomes_categorias.get(
            categoria, categoria.replace('_', ' ').capitalize()
        )

        item['valor_categoria'] = categoria
        item['nome_categoria'] = nome_categoria

        categorias_itens[categoria] = nome_categoria

    return nomes_problemas, itens_por_ordem, categorias_itens

@app.route('/')
def index():
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    if g.usuario.get("papel") == "admin":
        total_viaturas = len(get_viatura())
        disponiveis = get_count_viatura('disponivel')
        manutencao = get_count_viatura('alerta')
        indisponiveis = get_count_viatura('oficina')

        # Calcula o custo das manutenções concluídas no mês atual
        var_servicos = get_servicos()

        custo_mensal = 0
        data_atual = datetime.now()

        for i in var_servicos:

            if i['status_os'] == 'concluida' and i['data_fechamento']:

                data = datetime.strptime(
                    i['data_fechamento'],
                    "%a, %d %b %Y %H:%M:%S GMT"
                )

                if data.month == data_atual.month and data.year == data_atual.year:
                    custo_mensal += i['custo_total']

        # Formata o custo para o padrão monetário brasileiro
        custo_mensal = f"{custo_mensal:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        if total_viaturas > 0:
            taxa_disponibilidade = int((disponiveis / total_viaturas) * 100)
        else:
            taxa_disponibilidade = None

        var_dados = {
            "total_viaturas": total_viaturas,
            "disponiveis": disponiveis,
            "manutencao": manutencao,
            "indisponiveis": indisponiveis,
            "taxa_disponibilidade": taxa_disponibilidade,
            "custo_mensal": custo_mensal
        }

        situacoes = ["Disponíveis", "Manutenção", "Indisponíveis"]
        quantidades = [disponiveis, manutencao, indisponiveis]
        cores = ["#15803d", "#d97706", "#dc2626"]

        # Gráfico de colunas
        figura_barras = Figure(figsize=(4.6, 2.7), layout="constrained")
        eixo = figura_barras.subplots()

        barras = eixo.bar(situacoes, quantidades, color=cores)
        eixo.bar_label(barras, padding=3)
        eixo.set_ylabel("Viaturas")
        eixo.set_ylim(0, max(1, max(quantidades)) * 1.2)

        var_dados["grafico_barras"] = grafico_png(figura_barras)

        # Gráfico de pizza
        var_dados["grafico_pizza"] = None

        if sum(quantidades) > 0:
            figura_pizza = Figure(figsize=(4.6, 2.7), layout="constrained")
            eixo = figura_pizza.subplots()

            eixo.pie(
                quantidades,
                colors=cores,
                startangle=90,
                autopct=lambda percentual: f"{percentual:.0f}%" if percentual else "",
            )
            eixo.legend(situacoes, loc="center left", bbox_to_anchor=(1, 0.5))

            var_dados["grafico_pizza"] = grafico_png(figura_pizza)

        # Barras horizontais com os valores de exemplo do HTML
        var_dados["grafico_falhas"] = None
        var_dados["erro_falhas"] = False
        try:
            var_falhas, status = get_count_falhas()
            if status == 200 and isinstance(var_falhas, list):

                if var_falhas:
                    figura_falhas = Figure(
                        figsize=(4.6, 2.7),
                        layout="constrained"
                    )
                    eixo = figura_falhas.subplots()
                    motivos = []
                    percentuais = []
                    for i in var_falhas:
                        motivos.append(i["motivo"])
                        percentuais.append(i["percentual"])
                    barras = eixo.barh(
                        motivos,
                        percentuais,
                        color="#0f172a"
                    )
                    eixo.bar_label(barras, fmt="%.1f%%", padding=3)
                    eixo.set_xlim(0, 118)
                    eixo.invert_yaxis()
                    eixo.set_xticks([])
                    var_dados["grafico_falhas"] = grafico_png(
                        figura_falhas
                    )
            else:
                var_dados["erro_falhas"] = True

        except requests.exceptions.RequestException:
            var_dados["erro_falhas"] = True

    else:
        quant_check = get_count_check(g.usuario.get("id_policial"))

        var_dados = {
            "quant_check": quant_check
        }

    return render_template('dashboard.html', var_dados=var_dados)

#########  <a href="{{ url_for('listar_checklits') }}">Checklists</a>
@app.route('/frota', methods=['GET'])
@login_required
def frota():
    return render_template('frota.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == "POST":
        email = request.form.get('email')
        senha = request.form.get('senha')
        if not email or not senha:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('login'))

        try:
            plg1, status = login_usuario(email, senha)

            if status == 201 and plg1.get("access_token"):

                session.clear()

                session['access_token'] = plg1['access_token']

                session['usuario'] = plg1['user']

                flash('Login realizado com sucesso!', 'success')
                return redirect(url_for('dashboard'))

            else:
                flash('Usuário ou senha incorretos', 'danger')
                return redirect(url_for('login'))

        except Exception as e:
            print(f'Error: {e}')
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('login'))

    var_cargos, status = get_cargo_cadastro()
    if status == 200:
        return render_template('login.html', var_cargos=var_cargos)
    else:
        return render_template('login.html', var_cargos=[])


@app.route('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/listar_policial', methods=['GET', 'POST'])
@role_required("admin")
def listar_policial():
    var_policial = get_policial()
    var_cargos, status = get_cargo()

    return render_template('listar_policial.html', var_policial=var_policial, var_cargos=var_cargos)


@app.route('/listar_viatura', methods=['GET'])
@login_required
def listar_viatura():
    var_modelos = get_modelo()
    var_viatura = get_viatura()
    for i in var_viatura:
        status = i['status_atual'].capitalize()
        i['status_atual'] = status

    return render_template('listar_viatura.html', var_viatura=var_viatura, var_modelos=var_modelos)


@app.route('/listar_itens', methods=['GET'])
@role_required("admin")
def listar_itens():
    var_itens = get_itens()
    var_categoria = get_categoria()

    for item in var_itens:
        categ_item = item['categoria'].replace("_", " ")
        categ_item1 = categ_item.capitalize()
        item['categoria'] = categ_item1

    for categ in var_categoria:
        categ1 = categ['nome_categoria'].replace("_", " ").capitalize()
        categ['nome_categoria'] = categ1

    return render_template('listar_itens.html', var_itens=var_itens, var_categoria=var_categoria)


@app.route('/listar_servicos', methods=['GET', 'POST'])
@login_required
def listar_servicos():
    if request.method == 'POST':
        if g.usuario.get('papel') != 'admin':
            flash("Você não possui permissão", "danger")
            return redirect(url_for('listar_servicos'))

        var_id = request.form.get('form_ordem')
        status_os = request.form.get('form_status')
        itens = request.form.getlist('form_itens')
        motivo_cancelamento = request.form.get('form_motivo_cancelamento', "Nenhum")

        if not var_id or not status_os:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('listar_servicos'))

        try:
            l_itens = []

            for i in itens:
                l_itens.append(int(i))

            if motivo_cancelamento and motivo_cancelamento != 'Nenhum':
                ps1, status = put_ordem_servico(status_os=status_os, var_id=int(var_id), itens=l_itens, motivo_cancelamento=motivo_cancelamento)

            else:
                ps1, status = put_ordem_servico(status_os=status_os, var_id=int(var_id), itens=l_itens)

            if status == 200:
                flash(ps1.get("msg"), "success")

            else:
                flash(ps1.get("msg", "Erro ao atualizar ordem"), "danger")

        except Exception as e:
            print(f'Error: {e}')

            flash("Falha no Sistema Interno, Tente Novamente mais Tarde.", "warning")

        return redirect(url_for('listar_servicos'))

    var_servicos = get_servicos()
    var_ordem_itens = []
    var_itens = []

    if g.usuario.get('papel') == 'admin':
        var_itens = get_itens()
        var_ordem_itens, status = get_ordem_itens()
        if status != 200:
            var_ordem_itens = []

    # Consulta os itens disponíveis para o administrador
    if g.usuario.get('papel') == 'admin':
        var_itens = get_itens()
        var_ordem_itens, status = get_ordem_itens()

        if status != 200:
            var_ordem_itens = []

    nomes_problemas, itens_por_ordem, categorias_itens = formatar_servicos(
        var_servicos, var_ordem_itens, var_itens
    )

    return render_template('listar_servicos.html', var_servicos=var_servicos, var_ordem_itens=var_ordem_itens,
                           var_itens=var_itens, nomes_problemas=nomes_problemas, itens_por_ordem=itens_por_ordem,
                           categorias_itens=categorias_itens)


@app.route('/listar_checklists', methods=['GET'])
@app.route('/listar_checklists/<var_id>', methods=['GET'])
@login_required
def listar_checklists(var_id=None):
    if g.usuario['papel'] != 'admin':
        var_id = g.usuario['id_policial']

    if var_id:
        var_checklists, status = get_checklist_id(var_id)
    else:
        var_checklists, status = get_checklists()

    if status != 200:
        flash("Erro ao tentar exibir Checklists", "danger")
        var_checklists = []

    # Filtra as checklists pelo prefixo pesquisado
    prefixo = request.args.get('prefixo', '').strip().lower()

    if prefixo:
        resultado = []
        for i in var_checklists:
            if i['viatura']['prefixo'].lower().startswith(prefixo):
                resultado.append(i)

        var_checklists = resultado

    # Consulta as falhas disponíveis para solicitação
    pendencias, consultadas = consultar_pendencias(var_checklists)

    for i in var_checklists:
        i['data_hora'] = formatar_data(i['data_hora'])

    return render_template('listar_checklits.html', var_checklists=var_checklists, pendencias=pendencias, var_ordens_consultadas=consultadas)

@app.route('/registro_servico', methods=['GET', 'POST'])
@app.route('/registro_servico/<int:via_id>/<int:check_id>', methods=['GET', 'POST'])
@login_required
def registro_servico(via_id=None,check_id=None):
    if not via_id or not check_id:
        flash("Informações invalidas", "warning")
        return redirect(url_for('listar_checklists'))

    if request.method == "POST":
        viatura_id = via_id
        checklist_id = check_id

        if not viatura_id or not checklist_id:
            flash("Preencha todos os campos", "danger")
        else:
            try:
                # Solicita as ordens das falhas pendentes
                ps1, status = post_servicos(
                    viatura_id=int(viatura_id),
                    checklist_id=int(checklist_id)
                )

                if status == 201:
                    flash(ps1.get("msg"), "success")
                elif status == 409:
                    flash(ps1.get("msg"), "warning")
                else:
                    flash(ps1.get("msg", "Não foi possível solicitar a manutenção"), "danger")

            except Exception as e:
                print(f'Error: {e}')
                flash("Falha no Sistema Interno, Tente Novamente mais Tarde.", "warning")

        if g.usuario['papel'] == 'admin':
            return redirect(url_for('listar_checklists'))

        return redirect(url_for('listar_checklists',var_id=g.usuario['id_policial']))

    # Consulta diretamente a checklist selecionada
    var_check, status = info_checklist(check_id)

    if status != 200:
        flash(var_check.get('msg'), "danger")
        return redirect(url_for('listar_checklists'))

    if var_check['viatura']['id_viatura'] != via_id:
        flash("Checklist inválida para a viatura", "danger")
        return redirect(url_for('listar_checklists'))

    # Recupera as falhas disponíveis para solicitação
    pendencias, consultadas = consultar_pendencias([var_check])

    if not consultadas:
        return redirect(url_for('listar_checklists'))

    var_falhas = pendencias.get(var_check['id_checklist'], [])

    print(f'''
check: {var_check}
falhas: {var_falhas}
var_id: {via_id}
''')

    for f in var_falhas:
        f['nome_problema'] = f['problema'].replace('_', ' ').capitalize()

    return render_template('registro_servico.html',var_check=var_check, var_falhas=var_falhas)


@app.route('/cadastrar_viatura', methods=['GET', 'POST'])
@role_required("admin")
def cadastrar_viatura():
    if request.method == "POST":
        placa = request.form.get('form_placa')
        modelo = request.form.get('form_modelo')
        ano = request.form.get('form_ano')
        km_atual = request.form.get('form_km_atual')

        if not placa or not modelo or not ano or not km_atual or modelo == "None":
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('cadastrar_viatura'))

        try:
            pv1 = post_viatura(placa=placa, modelo=modelo, ano=ano, km_atual=km_atual)
            print(f'pv1: {pv1}')
            if pv1 == 201:
                flash("Viatura cadastrada com sucesso!", "success")
                return redirect(url_for('listar_viatura'))
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(url_for('cadastrar_viatura'))

        except Exception as e:
            print(f'Error: {e}')
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('cadastrar_viatura'))
    var_modelos = get_modelo()
    return render_template('cadastro_viatura.html', var_modelos=var_modelos)


@app.route('/cadastrar_policial', methods=['GET', 'POST'])
@role_required("admin")
def cadastrar_policial():
    if request.method == "POST":
        nome = request.form.get('form_nome')
        email = request.form.get('form_email')
        senha = request.form.get('form_senha')
        cargo = request.form.get('form_cargo')

        if not nome or not email or not senha or not cargo:
            print('error: valores inválidos')
            flash("Digite em todos os campos", "danger")
            return redirect(url_for('cadastrar_policial'))

        try:
            pp1 = post_policial(nome=nome, email=email, senha=senha, cargo_patente=cargo)

            if pp1 == 201:
                flash("Policial cadastrado com sucesso!", "success")
                return redirect(url_for('listar_policial'))
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(request.referrer)

        except Exception as e:
            print(f'Error: {e}')
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('cadastrar_policial'))

    var_cargos, status = get_cargo()
    if status != 200:
        flash("Não foi possível carregar os cargos", "danger")
        var_cargos = []

    for i in var_cargos:
        nome_c = i['nome_cargo'].replace("-", " ")
        nome_c1 = nome_c.replace("_", " ")
        i['nome_cargo'] = nome_c1
    return render_template('cadastro_policial.html', var_cargos=var_cargos)


@app.route('/cadastrar_item', methods=['GET', 'POST'])
@role_required("admin")
def cadastrar_item():
    origem = request.args.get('origem')
    if request.method == "POST":
        nome = request.form.get('form_nome')
        descricao = request.form.get('form_descricao')
        categoria = request.form.get('form_categoria')
        valor_unitario = request.form.get('form_valor')

        if not nome or not descricao or not categoria or not valor_unitario or categoria == "none":
            print('error: valores invalidos')
            flash("Digite em todos os campos", 'danger')
            return redirect(url_for('cadastrar_item'))

        try:
            pi1 = post_item(nome_item=nome, descricao=descricao, categoria_falha=categoria,
                            valor_unitario=valor_unitario)

            if pi1 == 201:
                flash("Viatura cadastrada com sucesso!", "success")

                if origem == "servicos":
                    return redirect(url_for('listar_servicos'))

                return redirect(url_for('listar_item'))
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(url_for('cadastrar_item'))

        except Exception as e:
            print(f'Error: {e}')
            flash(f'Falha no Sistema Interno,{e} Tente Novamente mais Tarde', 'warning')
            return redirect(url_for('cadastrar_item'))

    var_categoria = get_categoria()

    for categ in var_categoria:
        categ1 = categ['nome_categoria'].replace("_", " ").capitalize()
        categ['nome_categoria'] = categ1
    return render_template('cadastro_item.html', var_categoria=var_categoria)


@app.route('/cadastrar_cargo', methods=['POST'])
@role_required("admin")
def cadastrar_cargo():
    if request.method == "POST":
        nome = request.form.get('form_nome')
        categoria = request.form.get('form_categoria')

        if not nome or not categoria:
            flash("Preencha todos os campos", "danger")
            return redirect(request.referrer)

        try:
            pc1 = post_cargo(nome_cargo=nome, categoria=categoria)

            if pc1 == 201:
                flash("Cargo cadastrado com sucesso!", "success")
                return redirect(request.referrer)
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(request.referrer)
        except Exception as e:
            print(f'Error: {e}')
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(request.referrer)


@app.route('/cadastrar_modelo', methods=['POST'])
@role_required("admin")
def cadastrar_modelo():
    if request.method == "POST":
        modelo = request.form.get('form_modelo')
        marca = request.form.get('form_marca')

        if not modelo or not marca:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('cadastrar_viatura'))

        try:
            pm1 = post_modelo(modelo=modelo, marca=marca)

            if pm1 == 201:
                flash("Cargo cadastrado com sucesso!", "success")
                return redirect(url_for('cadastrar_viatura'))
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(url_for('cadastrar_viatura'))
        except Exception as e:
            print(f'Error: {e}')
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('cadastrar_viatura'))


@app.route('/editar_viatura/<var_id>', methods=['POST'])
@role_required("admin")
def editar_viatura(var_id):
    if request.method == "POST":
        placa = request.form.get('form-placa')
        modelo = request.form.get('form-modelo')
        ano = request.form.get('form-ano')
        km_atual = request.form.get('form-odometro')

        if not placa or not modelo or not ano or not km_atual:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('listar_viatura'))
        try:
            put_v1 = put_viatura(placa=placa, ano=ano, km_atual=km_atual, modelo=int(modelo),
                                 var_id=var_id)

            if put_v1 == 200:
                flash("Viatura editada com sucesso", "success")
                return redirect(url_for('listar_viatura'))
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(url_for('listar_viatura'))

        except Exception as e:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            print(f'Error: {e}')
            return redirect(url_for('listar_viatura'))


@app.route('/editar_policial/<var_id>', methods=['POST'])
@role_required("admin")
def editar_policial(var_id):
    if request.method == "POST":
        nome = request.form.get('form_nome')
        email = request.form.get('form_email')
        cargo = request.form.get('form_cargo')

        if not nome or not email or not cargo:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('listar_policial'))
        try:
            put_p1 = put_policial(nome=nome, email=email, cargo_patente=cargo,
                                  var_id=var_id)

            if put_p1 == 200:
                flash("Policial editada com sucesso", "success")
                return redirect(url_for('listar_policial'))
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(url_for('listar_policial'))

        except Exception as e:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            print(f'Error: {e}')
            return redirect(url_for('listar_policial'))


@app.route('/editar_item/<var_id>', methods=['POST'])
@role_required("admin")
def editar_item(var_id):
    if request.method == "POST":
        nome = request.form.get('form_nome')
        descricao = request.form.get('form_descricao')
        categoria = request.form.get('form_categoria')
        valor = request.form.get('form_valor')

        if not nome or not descricao or not categoria or not valor:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('listar_responsavel'))
        try:
            put_r1 = put_item(nome_item=nome, descricao=descricao, categoria=categoria, valor_unitario=valor,
                              var_id=var_id)

            if put_r1 == 200:
                flash("Item editada com sucesso", "success")
                return redirect(url_for('listar_responsavel'))
            else:
                flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', "danger")
                return redirect(url_for('listar_responsavel'))

        except Exception as e:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            print(f'Error: {e}')
            return redirect(url_for('listar_responsavel'))


@app.route('/deletar_viatura/<var_id>', methods=['POST'])
@role_required("admin")
def deletar_viatura(var_id):
    if request.method == "POST":
        delete_v1 = delete_viatura(var_id)

        if delete_v1 == 200:
            flash("Viatura deletado com sucesso", "success")
            return redirect(url_for('listar_viatura'))
        else:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('listar_viatura'))


@app.route('/deletar_policial/<var_id>', methods=['POST'])
@role_required("admin")
def deletar_policial(var_id):
    if request.method == "POST":
        delete_r = delete_policial(var_id)
        if delete_r == 200:
            flash("Policial deletado com sucesso", "success")
            return redirect(url_for('listar_policial'))
        else:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('listar_policial'))


@app.route('/deletar_item/<var_id>', methods=['POST'])
@role_required("admin")
def deletar_item(var_id):
    delete_i = delete_item(var_id)

    if delete_i == 200:
        flash("Item deletado com sucesso", "success")
        return redirect(url_for('listar_item'))
    else:
        flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
        return redirect(url_for('listar_item'))


@app.route('/pesquisa_viatura', methods=['POST'])
@login_required
def pesquisa_viatura():
    if request.method == "POST":
        v_text = request.form.get('form_pesquisa')
        if not v_text:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('listar_viatura'))
        elif v_text.isalpha():
            flash("Digite o Prefixo da Viatura", "danger")
            return redirect(url_for('listar_viatura'))

        var_pesquisa_v,status_v = pesquisar_viatura(v_text)
        var_modelo = get_modelo()

        print('status', status_v)
        for i in var_pesquisa_v:
            status = i['status_atual'].capitalize()
            i['status_atual'] = status
        if status_v == 200:
            flash(f'Resultado da pesquisa: {v_text}', 'success')
            return render_template('pesquisa_viatura.html', var_viatura=var_pesquisa_v, var_modelos=var_modelo)
        elif status_v == 400:
            flash(f'Item não encontrado', 'danger')
            return redirect(url_for('listar_viatura'))
        else:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('listar_viatura'))


@app.route('/pesquisa_itens', methods=['POST'])
@role_required("admin")
def pesquisa_itens():
    if request.method == "POST":
        v_text = request.form.get('form_pesquisa')
        if not v_text:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('listar_itens'))

        var_pesquisa_i, status_i = pesquisar_itens(v_text)

        print('status', status_i)
        if status_i == 200:
            flash(f'Resultado da pesquisa: {v_text}', 'success')
            var_categ = get_categoria()
            return render_template('pesquisa_itens.html', var_itens=var_pesquisa_i, var_categ=var_categ)
        elif status_i == 400:
            flash(f'Item não encontrado', 'danger')
            return redirect(url_for('listar_itens'))
        else:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('listar_itens'))



@app.route('/pesquisa_policiais', methods=['POST'])
@role_required("admin")
def pesquisa_policiais():
    if request.method == "POST":
        nome = request.form.get('form_pesquisa')
        if not nome:
            flash("Preencha todos os campos", "danger")
            return redirect(url_for('listar_policial'))

        var_pesquisa_p, status_p = pesquisar_polical(nome)
        var_cargos, status = get_cargo()


        if status_p == 200:
            flash(f'Resultado da pesquisa: {nome}', 'success')
            return render_template('pesquisa_policiais.html', var_policiais=var_pesquisa_p, var_cargos=var_cargos)
        elif status_p == 400:
            flash(f'Item não encontrado', 'danger')
            return redirect(url_for('listar_policial'))
        else:
            flash('Falha no Sistema Interno, Tente Novamente mais Tarde.', 'warning')
            return redirect(url_for('listar_policial'))


@app.route("/pesquisa_checklist", methods=['POST'])
@login_required
def pesquisa_checklist():
    # Recupera o prefixo informado na pesquisa
    prefixo = request.form.get('form_pesquisa', '').strip()

    if not prefixo:
        flash("Preencha todos os campos", "danger")

    return redirect(url_for('listar_checklists', prefixo=prefixo))


if __name__ == '__main__':
    app.run(debug=True, port=5004, host='0.0.0.0')
