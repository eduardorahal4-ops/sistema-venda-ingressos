import random
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db import transaction
from django.contrib import messages
from django.views.decorators.http import require_POST
from .models import Evento, Compra, Ingresso
from .tasks import processar_pagamento


def registrar_compra_atomica(evento_id, nome_cliente, email_cliente, quantidade, forcar_recusa=False, simular_falha=False):
    """Função reutilizável com bloqueio de linha no banco (select_for_update) para evitar concorrência."""
    with transaction.atomic():
        evento = Evento.objects.select_for_update().get(id=evento_id)

        if evento.status != 'ATIVO' or evento.quantidade_disponivel < quantidade:
            raise ValueError(f"Ingressos insuficientes para '{evento.nome}'. Disponível: {evento.quantidade_disponivel}.")

        evento.quantidade_disponivel -= quantidade
        evento.save()

        valor_total = evento.valor_unitario * quantidade

        compra = Compra.objects.create(
            nome_cliente=nome_cliente,
            email_cliente=email_cliente,
            evento=evento,
            quantidade=quantidade,
            valor_total=valor_total,
            status='AGUARDANDO_PAGAMENTO',
            forcar_recusa_pagamento=forcar_recusa,
            simular_falha_temporaria=simular_falha,
        )

        # Publica a tarefa na fila 'pagamentos' somente após salvar no banco
        transaction.on_commit(lambda: processar_pagamento.delay(compra.id))
        return compra


def index(request):
    eventos = Evento.objects.all().order_by('data_horario')

    if request.method == 'POST':
        evento_id = request.POST.get('evento_id')
        nome_cliente = request.POST.get('nome_cliente')
        email_cliente = request.POST.get('email_cliente')
        quantidade = int(request.POST.get('quantidade', 1))
        forcar_recusa = request.POST.get('forcar_recusa') == 'on'
        simular_falha = request.POST.get('simular_falha') == 'on'

        try:
            if quantidade <= 0:
                raise ValueError("A quantidade deve ser pelo menos 1.")
            compra = registrar_compra_atomica(
                evento_id, nome_cliente, email_cliente, quantidade, forcar_recusa, simular_falha
            )
            return redirect('acompanhar_compra', codigo=compra.codigo)
        except ValueError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"Erro ao registrar compra: {e}")

    return render(request, 'vendas/index.html', {'eventos': eventos})


def acompanhar_compra(request, codigo):
    compra = get_object_or_404(Compra, codigo=codigo)
    return render(request, 'vendas/acompanhar.html', {'compra': compra})


def api_status_compra(request, codigo):
    compra = get_object_or_404(Compra, codigo=codigo)
    ingressos = list(compra.ingressos.values('codigo_unico', 'nome_cliente', 'data_emissao', 'status'))
    for ing in ingressos:
        ing['codigo_unico'] = str(ing['codigo_unico'])
        ing['data_emissao'] = ing['data_emissao'].strftime('%d/%m/%Y %H:%M:%S')

    return JsonResponse({
        'id': compra.id,
        'status': compra.status,
        'status_display': compra.get_status_display(),
        'mensagem_erro': compra.mensagem_erro,
        'ingressos': ingressos,
    })


def dashboard(request):
    eventos = Evento.objects.filter(status='ATIVO')
    return render(request, 'vendas/dashboard.html', {'eventos': eventos})


def api_dashboard_dados(request):
    pendentes_status = [
        'AGUARDANDO_PAGAMENTO', 'PROCESSANDO_PAGAMENTO',
        'PAGAMENTO_APROVADO', 'EMITINDO_INGRESSOS', 'AGUARDANDO_NOTIFICACAO'
    ]
    aprovados_status = [
        'PAGAMENTO_APROVADO', 'EMITINDO_INGRESSOS', 'AGUARDANDO_NOTIFICACAO', 'CONCLUIDO'
    ]

    compras_recentes = Compra.objects.select_related('evento').order_by('-criado_em')[:50]
    lista_compras = [
        {
            'id': c.id,
            'codigo': str(c.codigo),
            'cliente': c.nome_cliente,
            'evento': c.evento.nome,
            'quantidade': c.quantidade,
            'valor_total': f"{c.valor_total:.2f}",
            'status': c.status,
            'status_display': c.get_status_display(),
        }
        for c in compras_recentes
    ]

    return JsonResponse({
        'total_eventos': Evento.objects.count(),
        'total_compras': Compra.objects.count(),
        'compras_pendentes': Compra.objects.filter(status__in=pendentes_status).count(),
        'compras_concluidas': Compra.objects.filter(status='CONCLUIDO').count(),
        'pagamentos_aprovados': Compra.objects.filter(status__in=aprovados_status).count(),
        'pagamentos_recusados': Compra.objects.filter(status='PAGAMENTO_RECUSADO').count(),
        'ingressos_emitidos': Ingresso.objects.count(),
        'compras_falhas': Compra.objects.filter(status='ERRO').count(),
        'compras': lista_compras,
    })


@require_POST
def simular_demanda(request):
    evento_id = request.POST.get('evento_id')
    qtd_solicitacoes = int(request.POST.get('qtd_solicitacoes', 10))

    sucesso = 0
    falhas = 0
    for i in range(1, qtd_solicitacoes + 1):
        try:
            registrar_compra_atomica(
                evento_id=evento_id,
                nome_cliente=f"Cliente Simulado #{i}",
                email_cliente=f"cliente{i}@teste.com",
                quantidade=1,
            )
            sucesso += 1
        except Exception:
            falhas += 1

    messages.success(request, f"Simulação concluída: {sucesso} compras enfileiradas e {falhas} recusadas por falta de estoque.")
    return redirect('dashboard')