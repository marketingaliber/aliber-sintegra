"""Rotina automatica: a partir do dia 1o gera o SINTEGRA do mes anterior, copia para a area de trabalho e envia o
pacote para a contabilidade.

Desde a 2.6 roda como VIGIA: um processo leve em segundo plano (iniciado ao entrar no Windows, ao abrir o app e,
como garantia, por uma tarefa agendada de hora em hora) que confere a cada 5 minutos se ha mes pendente e tenta
de novo sozinho quando algo falha. Antes so rodava uma vez, no momento do login."""
import json, os, shutil, socket, subprocess, sys, threading, time, traceback
from datetime import date, datetime, timedelta

APP_DIR = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'AliberSintegra')
ESTADO = os.path.join(APP_DIR, 'estado.json')
LOG = os.path.join(APP_DIR, 'automatico.log')
CHAVE_RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'
NOME_RUN = 'AliberSintegra'
ESPERAS_REENVIO = [2, 5, 10, 15, 30, 30, 30]  # minutos entre tentativas de envio (~2 h no total)
CONFIG = os.path.join(APP_DIR, 'config.json')
NOME_TAREFA = 'Aliber SINTEGRA'          # tarefa agendada do Windows (de hora em hora, garante o vigia)
PORTA_VIGIA, PORTA_TESTE = 47913, 47914  # travas de instancia unica
TICK = 300                               # vigia confere a cada 5 minutos
HORA_MINIMA_DIA1 = 6                     # no dia 1o, so a partir das 6h (NFC-e da virada do mes ja transmitidas)
ULTIMO = {'motivo': ''}                  # motivo do ultimo resultado de executar()


# ---------------- utilidades ----------------
def log(msg):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        if os.path.isfile(LOG) and os.path.getsize(LOG) > 1_000_000:
            os.replace(LOG, LOG + '.1')
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(f'{datetime.now():%d/%m/%Y %H:%M:%S}  {msg}\n')
    except Exception:
        pass


def mes_anterior(hoje=None):
    hoje = hoje or date.today()
    a, m = (hoje.year, hoje.month - 1) if hoje.month > 1 else (hoje.year - 1, 12)
    return f'{a}-{m:02d}'


def mes_atual(hoje=None):
    hoje = hoje or date.today()
    return f'{hoje.year}-{hoje.month:02d}'


def proximo_envio(estado, hoje=None):
    """(data do proximo envio automatico, periodo referente)."""
    hoje = hoje or date.today()
    alvo = mes_anterior(hoje)
    if alvo >= estado.get('inicio_auto', '9999') and alvo not in estado.get('enviados', {}):
        return hoje, alvo
    a, m = (hoje.year, hoje.month + 1) if hoje.month < 12 else (hoje.year + 1, 1)
    return date(a, m, 1), mes_atual(hoje)


def carregar_config():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def carregar_estado():
    try:
        with open(ESTADO, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_estado(e):
    os.makedirs(APP_DIR, exist_ok=True)
    tmp = ESTADO + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(e, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ESTADO)


def marcar_enviado(periodo, automatico):
    e = carregar_estado()
    e.setdefault('enviados', {})[periodo] = dict(data=f'{datetime.now():%d/%m/%Y %H:%M}',
                                                 modo='automático' if automatico else 'manual')
    salvar_estado(e)


def area_de_trabalho():
    """Pasta da Area de Trabalho do usuario (inclusive quando redirecionada para o OneDrive)."""
    if sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0 and os.path.isdir(buf.value):
                return buf.value
        except Exception:
            pass
    for p in (os.path.join(os.path.expanduser('~'), 'Desktop'),
              os.path.join(os.path.expanduser('~'), 'OneDrive', 'Desktop'),
              os.path.join(os.path.expanduser('~'), 'Área de Trabalho')):
        if os.path.isdir(p):
            return p
    return os.path.expanduser('~')


def comando_inicializacao():
    if getattr(sys, 'frozen', False):
        return f'"{sys.executable}" --automatico'
    pyw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    app = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app.py')
    return f'"{pyw if os.path.isfile(pyw) else sys.executable}" "{app}" --automatico'


SEM_JANELA = 0x08000000  # CREATE_NO_WINDOW


def _schtasks(*args):
    try:
        r = subprocess.run(['schtasks', *args], capture_output=True, text=True, timeout=30,
                           creationflags=SEM_JANELA if sys.platform == 'win32' else 0)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except Exception as e:
        return False, str(e)


def configurar_tarefa(ativar):
    """Tarefa agendada de hora em hora (usuario atual, sem administrador) que garante o vigia rodando."""
    if sys.platform != 'win32':
        return None
    if ativar:
        ok, msg = _schtasks('/Create', '/F', '/SC', 'HOURLY', '/TN', NOME_TAREFA, '/TR', comando_inicializacao())
    else:
        ok, msg = _schtasks('/Delete', '/F', '/TN', NOME_TAREFA)
        ok = True
    if not ok:
        log(f'Tarefa agendada ({"criar" if ativar else "remover"}) falhou: {msg}')
    return ok


def tarefa_agendada_ok():
    if sys.platform != 'win32':
        return None
    return _schtasks('/Query', '/TN', NOME_TAREFA)[0]


def vigia_rodando():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(('127.0.0.1', PORTA_VIGIA))
        return False
    except OSError:
        return True
    finally:
        s.close()


def iniciar_vigia():
    """Abre o vigia em segundo plano, se ainda nao estiver rodando."""
    if vigia_rodando():
        return False
    cmd = comando_inicializacao()
    try:
        DETACHED = 0x00000008 | 0x00000200
        subprocess.Popen(cmd, creationflags=DETACHED if sys.platform == 'win32' else 0, close_fds=True,
                         shell=sys.platform != 'win32')
        return True
    except Exception:
        log('Falha ao iniciar o vigia: ' + traceback.format_exc())
        return False


def configurar_inicializacao(ativar):
    """Liga/desliga o envio automatico: inicio com o Windows (HKCU\\...\\Run) + tarefa agendada de hora em hora."""
    if sys.platform != 'win32':
        return False
    configurar_tarefa(ativar)
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_SET_VALUE) as k:
            if ativar:
                winreg.SetValueEx(k, NOME_RUN, 0, winreg.REG_SZ, comando_inicializacao())
            else:
                try:
                    winreg.DeleteValue(k, NOME_RUN)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        log('Falha ao configurar inicialização: ' + traceback.format_exc())
        return False


class InstanciaUnica:
    """Impede duas rotinas automaticas ao mesmo tempo."""

    def __init__(self, porta=PORTA_VIGIA):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.s.bind(('127.0.0.1', porta))
            self.ok = True
        except OSError:
            self.ok = False


# ---------------- rotina ----------------
def precisa_rodar(cfg, estado, hoje=None):  # noqa
    if not cfg.get('auto'):
        return None
    alvo = mes_anterior(hoje)
    if alvo < estado.get('inicio_auto', '9999'):
        return None
    if alvo in estado.get('enviados', {}):
        return None
    return alvo


def inicializacao_registrada():
    """True/False se o programa esta registrado para iniciar com o Windows (None fora do Windows)."""
    if sys.platform != 'win32':
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN) as k:
            valor, _ = winreg.QueryValueEx(k, NOME_RUN)
        return '--automatico' in valor
    except OSError:
        return False


def executar(cfg, avisar, espera_inicial=45, dormir=time.sleep, hoje=None, teste=False, reenvios=None):
    """Executa a rotina. `avisar(tipo, titulo, texto)` mostra notificacoes (tipo: ok, alerta, erro).
    teste=True (modo simulacao): ignora o registro de envios, nao grava nada nele, salva em pasta TESTE,
    copia o .TXT para a Area de Trabalho com prefixo TESTE- e envia SO para o e-mail do cliente."""
    import motor_pdv, envio
    ULTIMO['motivo'] = ''
    estado = carregar_estado()
    T = 'TESTE · ' if teste else ''
    pre = '[TESTE] ' if teste else ''
    if teste:
        alvo = mes_anterior(hoje)
    else:
        alvo = precisa_rodar(cfg, estado, hoje)
        if not alvo:
            return 'nada'
    mm, aaaa = alvo[5:], alvo[:4]
    log(f'{pre}Rotina automática para {alvo} (data {"simulada" if teste else "do sistema"}: '
        f'{(hoje or date.today()):%d/%m/%Y}): aguardando {espera_inicial}s')
    dormir(espera_inicial)

    if not cfg.get('telefone'):
        avisar('erro', f'{T}Configuração incompleta', 'Abra o Aliber SINTEGRA e preencha as Configurações.')
        ULTIMO['motivo'] = 'configuração incompleta (telefone)'
        return 'erro'
    banco = motor_pdv.localizar_banco(cfg.get('banco'))
    if not banco:
        log(f'{pre}Banco do PDV+ não encontrado')
        avisar('erro', f'{T}Aliber SINTEGRA', 'Banco do PDV+ não encontrado. '
               'Abra o Aliber SINTEGRA e confira as configurações.')
        ULTIMO['motivo'] = 'banco do PDV+ não encontrado'
        return 'erro'
    base = cfg.get('pasta') or os.path.join(os.path.expanduser('~'), 'Documents', 'SINTEGRA')
    pasta = os.path.join(base, 'TESTE', alvo) if teste else os.path.join(base, alvo)
    try:
        r = motor_pdv.gerar(banco, alvo, cfg['telefone'], pasta, cfg.get('contato') or None, '1',
                            cfg.get('pasta_xml_originais') or None)
    except Exception as e:
        log(f'{pre}Erro ao gerar: ' + traceback.format_exc())
        ULTIMO['motivo'] = f'erro ao gerar: {type(e).__name__}: {e}'[:200]
        avisar('erro', f'{T}SINTEGRA {mm}/{aaaa} não foi gerado',
               f'Ocorreu um erro ({type(e).__name__}). Uma nova tentativa será feita automaticamente; se continuar, '
               'fale com a Aliber Informática.')
        return 'erro'

    desk = None
    if r.get('arquivo'):
        try:
            desk = os.path.join(area_de_trabalho(), ('TESTE-' if teste else '') + os.path.basename(r['arquivo']))
            shutil.copyfile(r['arquivo'], desk)
        except Exception:
            log(f'{pre}Falha ao copiar para a área de trabalho: ' + traceback.format_exc())
    if not teste:
        estado = carregar_estado()
        estado.setdefault('gerados', {})[alvo] = f'{datetime.now():%d/%m/%Y %H:%M}'
        salvar_estado(estado)
    log(f'{pre}Gerado {r.get("arquivo")} | área de trabalho: {desk}')

    bloqueios = motor_pdv.problemas_bloqueantes(r)
    if bloqueios:
        log(f'{pre}Envio bloqueado: ' + '; '.join(bloqueios))
        ULTIMO['motivo'] = '; '.join(bloqueios) + (': ' + '; '.join(r.get('erros', [])[:2]) if r.get('erros') else '')
        avisar('erro', f'{T}SINTEGRA {mm}/{aaaa} NÃO foi enviado',
               'O arquivo precisa ser conferido antes de ir para a contabilidade (' + '; '.join(bloqueios) +
               '). Fale com a Aliber Informática.')
        return 'bloqueado'

    assunto, texto, html, anexos = envio.montar_email_contabilidade(r, r['empresa'], automatico=True)
    para_real = envio.lista_emails(cfg.get('email_contabilidade'))
    if teste:
        para, cc = envio.lista_emails(cfg.get('email_cliente')), []
        reg, tar = inicializacao_registrada(), tarefa_agendada_ok()
        reg_txt = {True: 'SIM', False: 'NÃO (abra Configurações e clique em Salvar)', None: 'não verificado'}[reg]
        reg_txt += ' · tarefa agendada de hora em hora: ' + {True: 'SIM', False: 'NÃO', None: 'não verificado'}[tar]
        aviso = (f'ESTE É UM TESTE DO ENVIO AUTOMÁTICO (data simulada: {hoje:%d/%m/%Y}).\n'
                 f'No envio real, este e-mail iria para: {", ".join(para_real) or "(contabilidade não configurada)"}, '
                 f'com cópia para {cfg.get("email_cliente")}.\n'
                 f'Programa registrado para iniciar com o Windows: {reg_txt}.\n' + '-' * 60 + '\n\n')
        texto = aviso + texto
        html = ('<div style="font-family:Arial,sans-serif;background:#FFF4D6;border:1px solid #F2B33D;padding:10px 14px;'
                'margin-bottom:14px;font-size:13px">' + aviso.replace('-' * 60, '').strip().replace('\n', '<br>')
                + '</div>' + html)
        assunto = '[TESTE] ' + assunto
        esperas = [0]
    else:
        para, cc = para_real, envio.lista_emails(cfg.get('email_cliente'))
        esperas = [0] + (ESPERAS_REENVIO if reenvios is None else list(reenvios))
    try:
        senha = envio.revelar(cfg.get('senha_app'))
    except Exception:
        log(f'{pre}Não foi possível ler a senha de app: ' + traceback.format_exc()); senha = ''
    ultima = None
    for tentativa, espera in enumerate(esperas, start=1):
        if espera:
            dormir(espera * 60)
        try:
            n = envio.enviar(cfg.get('email_cliente'), senha, para, cc, assunto, texto, html, anexos,
                             alternativo=envio.alternativo_da_config(cfg))
            if not teste:
                marcar_enviado(alvo, automatico=True)
            log(f'{pre}Enviado para {para} em {n} e-mail(s) (tentativa {tentativa})')
            pend = r['extracao'].get('nao_lancadas', [])
            extra = (f' ATENÇÃO: {len(pend)} nota(s) de compra de {mm}/{aaaa} ainda não lançada(s) no PDV+ '
                     f'ficaram fora do arquivo ({"; ".join(pend[:3])}).') if pend else ''
            if teste:
                avisar('alerta' if pend else 'ok', f'{T}SINTEGRA {mm}/{aaaa} gerado e enviado',
                       f'Teste concluído: arquivo na Área de Trabalho (TESTE-...TXT) e e-mail enviado para '
                       f'{", ".join(para)}. No envio real iria para {", ".join(para_real) or "(não configurado)"}. '
                       'Nada foi marcado como enviado.' + extra)
            else:
                avisar('alerta' if pend else 'ok', f'SINTEGRA {mm}/{aaaa} enviado',
                       f'O arquivo foi salvo na Área de Trabalho e enviado para a contabilidade '
                       f'({", ".join(para)}) com os XMLs e o relatório em Excel.' + extra)
            return 'enviado'
        except envio.ErroEnvio as e:
            ultima = str(e)
            log(f'{pre}Tentativa {tentativa} falhou: {e}')
            if any(k in ultima for k in ('recusou o login', 'não configurado', 'limite do Gmail', 'recusou a chave',
                                         'ainda não tem permissão', 'antivírus deste computador')):
                break  # nao adianta repetir
    ULTIMO['motivo'] = ultima or ''
    if teste:
        avisar('erro', f'{T}SINTEGRA {mm}/{aaaa} gerado, mas o e-mail falhou',
               f'O arquivo está na Área de Trabalho (TESTE-...TXT). O envio falhou: {ultima}')
    else:
        avisar('alerta', f'SINTEGRA {mm}/{aaaa} gerado, mas NÃO enviado',
               f'O arquivo está na Área de Trabalho. O envio para a contabilidade falhou: {ultima} '
               'O Aliber SINTEGRA vai tentar de novo automaticamente.')
    return 'falhou_envio'


# ---------------- notificacao (janela no canto da tela) ----------------
def _janela_aviso(root, tipo, titulo, texto):
    import tkinter as tk
    from app import CARD, TXT, SUAVE, VERDE, AMARELO, VERMELHO, FONTE
    cores = {'ok': VERDE, 'alerta': AMARELO, 'erro': VERMELHO}
    j = tk.Toplevel(root)
    j.overrideredirect(True)
    j.attributes('-topmost', True)
    j.configure(bg=cores[tipo])
    corpo = tk.Frame(j, bg=CARD)
    corpo.pack(fill='both', expand=True, padx=(5, 0))
    topo = tk.Frame(corpo, bg=CARD); topo.pack(fill='x', padx=16, pady=(12, 0))
    tk.Label(topo, text='Aliber', bg=CARD, fg=VERMELHO, font=(FONTE, 10, 'bold')).pack(side='left')
    tk.Label(topo, text=' SINTEGRA', bg=CARD, fg='#3D8BFF', font=(FONTE, 10, 'bold')).pack(side='left')
    x = tk.Label(topo, text='✕', bg=CARD, fg=SUAVE, cursor='hand2', font=(FONTE, 11))
    x.pack(side='right'); x.bind('<Button-1>', lambda e: j.destroy())
    tk.Label(corpo, text=titulo, bg=CARD, fg=cores[tipo], font=(FONTE, 12, 'bold'), anchor='w',
             wraplength=380, justify='left').pack(fill='x', padx=16, pady=(6, 2))
    tk.Label(corpo, text=texto, bg=CARD, fg=TXT, font=(FONTE, 9), anchor='w', wraplength=380,
             justify='left').pack(fill='x', padx=16, pady=(0, 14))
    j.update_idletasks()
    w, h = 420, j.winfo_reqheight()
    j.geometry(f'{w}x{h}+{j.winfo_screenwidth() - w - 16}+{j.winfo_screenheight() - h - 60}')
    j.after(60000 if tipo != 'ok' else 30000, lambda: j.winfo_exists() and j.destroy())


def _rodar_com_avisos(trabalho, continuo=False):
    """Roda `trabalho(avisar, fim)` numa thread e mostra os avisos no canto da tela (Tk na thread principal)."""
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    fila, fim = [], {'ok': False}

    def avisar(tipo, titulo, texto):
        fila.append((tipo, titulo, texto))

    def alvo():
        try:
            trabalho(avisar, fim)
        except Exception:
            log('Falha inesperada: ' + traceback.format_exc())
        finally:
            fim['ok'] = True

    def ciclo():
        while fila:
            try:
                _janela_aviso(root, *fila.pop(0))
            except Exception:
                log('Falha ao mostrar aviso: ' + traceback.format_exc())
        abertas = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
        if fim['ok'] and not abertas and not fila:
            root.destroy(); return
        root.after(1000, ciclo)

    threading.Thread(target=alvo, daemon=True).start()
    root.after(1000, ciclo)
    root.mainloop()


# ---------------- vigia ----------------
def _espera_apos(resultado, motivo):
    """Quanto esperar ate a proxima tentativa, conforme o que deu errado."""
    m = (motivo or '').lower()
    if resultado == 'falhou_envio':
        if any(k in m for k in ('recusou o login', 'não configurado', 'limite do gmail', 'recusou a chave',
                                'ainda não tem permissão', 'antivírus deste computador')):
            return timedelta(hours=6)       # precisa de alguem corrigir: nao insistir
        return timedelta(minutes=30)        # internet / Gmail fora / bloqueio
    if resultado == 'bloqueado':
        return timedelta(hours=6)           # arquivo precisa ser conferido
    return timedelta(hours=1)               # erro ao gerar (ex.: banco ocupado)


def _deve_avisar(estado, periodo, tipo, agora):
    """Sucesso: sempre. Falha: no maximo um aviso a cada 6 horas para o mesmo mes e tipo."""
    if tipo == 'ok':
        return True
    a = estado.get('auto_aviso') or {}
    if a.get('periodo') == periodo and a.get('tipo') == tipo:
        try:
            return agora - datetime.fromisoformat(a['quando']) >= timedelta(hours=6)
        except Exception:
            return True
    return True


def _hora_permitida(agora):
    return not (agora.day == 1 and agora.hour < HORA_MINIMA_DIA1)


def ciclo_vigia(avisar, agora=None, espera_inicial=60):
    """Uma conferencia do vigia. Devolve o resultado ('nada', 'aguardando', 'enviado', 'falhou_envio', ...)."""
    agora = agora or datetime.now()
    cfg = carregar_config()
    if not cfg.get('auto'):
        return 'desligado'
    estado = carregar_estado()
    alvo = precisa_rodar(cfg, estado, agora.date())
    if not alvo:
        return 'nada'
    if not _hora_permitida(agora):
        return 'aguardando'
    prox = estado.get('auto_proxima')
    if prox and estado.get('auto_ultima', {}).get('periodo') == alvo:
        try:
            if agora < datetime.fromisoformat(prox):
                return 'aguardando'
        except Exception:
            pass
    avisos = []
    res = executar(cfg, lambda *a: avisos.append(a), espera_inicial=espera_inicial, hoje=agora.date(), reenvios=[])
    motivo = ULTIMO.get('motivo', '')
    estado = carregar_estado()
    estado['auto_ultima'] = dict(quando=agora.isoformat(timespec='seconds'), periodo=alvo,
                                 resultado=res, motivo=motivo)
    if res == 'enviado':
        estado.pop('auto_proxima', None)
    elif res != 'nada':
        estado['auto_proxima'] = (agora + _espera_apos(res, motivo)).isoformat(timespec='seconds')
        log(f'Vigia: {alvo} {res} ({motivo}). Nova tentativa em {estado["auto_proxima"]}')
    for tipo, titulo, texto in avisos:
        if _deve_avisar(estado, alvo, tipo, agora):
            avisar(tipo, titulo, texto)
            estado['auto_aviso'] = dict(periodo=alvo, tipo=tipo, quando=agora.isoformat(timespec='seconds'))
    salvar_estado(estado)
    return res


def rodar_vigia():
    trava = InstanciaUnica(PORTA_VIGIA)
    if not trava.ok:
        return  # ja existe um vigia rodando
    log(f'Vigia iniciado (pid {os.getpid()})')
    meu = os.path.abspath(__file__)
    try:
        assinatura = os.path.getmtime(meu)
    except OSError:
        assinatura = None

    def trabalho(avisar, fim):
        primeira = True
        while True:
            try:
                r = ciclo_vigia(avisar, espera_inicial=60 if primeira else 5)
            except Exception:
                log('Vigia: falha inesperada: ' + traceback.format_exc()); r = 'erro'
            primeira = False
            if r == 'desligado':
                log('Vigia encerrado: envio automático desligado nas Configurações')
                return
            for _ in range(TICK // 5):
                time.sleep(5)
            try:  # programa atualizado (troca de versao): reinicia o vigia com o codigo novo
                if assinatura and os.path.getmtime(meu) != assinatura:
                    log('Vigia: nova versão detectada, reiniciando')
                    trava.s.close()
                    iniciar_vigia()
                    return
            except OSError:
                pass

    _rodar_com_avisos(trabalho)


def rodar_em_segundo_plano(cfg, hoje=None):
    """hoje=None: vigia (modo normal). hoje=date(...): simulacao do envio automatico (teste), uma vez."""
    if hoje is None:
        return rodar_vigia()
    trava = InstanciaUnica(PORTA_TESTE)
    if not trava.ok:
        return

    def trabalho(avisar, fim):
        executar(cfg, avisar, espera_inicial=3, hoje=hoje, teste=True)

    _rodar_com_avisos(trabalho)
