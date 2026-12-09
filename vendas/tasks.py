import time
import random
import logging
from celery import shared_task
from django.db import transaction
from .models import Compra, Evento, Ingresso, Notificacao

logger = logging.getLogger(__name__)


@shared_task(bind=True, queue='pagamentos', max_retries=3, default_retry_delay=5)
def processar_pagamento(self, compra_id):
    try:
        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(id=compra_id)

            # Idempotência: evita reprocessar pagamento já concluído ou em andamento
            if compra.status not in ['AGUARDANDO_PAGAMENTO', 'ERRO']:
                logger.info(f"[Pagamento] Compra #{compra_id} já processada (status: {compra.status}). Ignorando.")
                return

            compra.status = 'PROCESSANDO_PAGAMENTO'
            compra.save(update_fields=['status', 'atualizado_em'])

        # Simula processamento externo (5 a 10 segundos conforme requisito 4.3)
        time.sleep(random.uniform(5, 10))

        # Simulação controlada de falha temporária (Requisito 9)
        compra.refresh_from_db()
        if compra.simular_falha_temporaria:
            # Desativa a flag na última tentativa ou após simular a falha para permitir recuperação
            if self.request.retries >= 1:
                Compra.objects.filter(id=compra_id).update(simular_falha_temporaria=False)
            raise RuntimeError("Falha temporária simulada no gateway de pagamento.")

        # Decide aprovação ou recusa (85% de aprovação por padrão, ou recusa forçada para testes)
        aprovado = False if compra.forcar_recusa_pagamento else (random.random() < 0.85)

        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(id=compra_id)

            if aprovado:
                compra.status = 'PAGAMENTO_APROVADO'
                compra.mensagem_erro = None
                compra.save(update_fields=['status', 'mensagem_erro', 'atualizado_em'])
                # Dispara próxima etapa somente após commit no banco
                transaction.on_commit(lambda: emitir_ingressos.delay(compra.id))
            else:
                compra.status = 'PAGAMENTO_RECUSADO'
                compra.save(update_fields=['status', 'atualizado_em'])

                # Idempotência na devolução de ingressos (Requisito 8)
                if not compra.estoque_devolvido:
                    evento = Evento.objects.select_for_update().get(id=compra.evento_id)
                    evento.quantidade_disponivel += compra.quantidade
                    evento.save()

                    compra.estoque_devolvido = True
                    compra.save(update_fields=['estoque_devolvido'])

    except Exception as exc:
        logger.error(f"[Pagamento] Erro na compra #{compra_id} (tentativa {self.request.retries + 1}/3): {exc}")
        Compra.objects.filter(id=compra_id).update(
            mensagem_erro=f"Tentativa {self.request.retries + 1}: {str(exc)}"
        )
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        else:
            # Se esgotar as 3 tentativas, marca como ERRO e devolve ingressos com segurança
            with transaction.atomic():
                compra = Compra.objects.select_for_update().get(id=compra_id)
                compra.status = 'ERRO'
                compra.save(update_fields=['status', 'atualizado_em'])
                if not compra.estoque_devolvido:
                    evento = Evento.objects.select_for_update().get(id=compra.evento_id)
                    evento.quantidade_disponivel += compra.quantidade
                    evento.save()
                    compra.estoque_devolvido = True
                    compra.save(update_fields=['estoque_devolvido'])


@shared_task(bind=True, queue='ingressos', max_retries=3, default_retry_delay=5)
def emitir_ingressos(self, compra_id):
    try:
        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(id=compra_id)

            # Idempotência: só emite se pagamento foi aprovado e ainda não emitiu
            if compra.status not in ['PAGAMENTO_APROVADO', 'ERRO']:
                logger.info(f"[Ingressos] Compra #{compra_id} em status {compra.status}. Ignorando.")
                return

            compra.status = 'EMITINDO_INGRESSOS'
            compra.save(update_fields=['status', 'atualizado_em'])

        # Simula geração dos ingressos (3 a 5 segundos conforme requisito 4.4)
        time.sleep(random.uniform(3, 5))

        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(id=compra_id)

            # Verifica quantos ingressos já existem para evitar duplicidade em reprocessamento
            existentes = Ingresso.objects.filter(compra=compra).count()
            faltantes = compra.quantidade - existentes

            for _ in range(faltantes):
                Ingresso.objects.create(
                    compra=compra,
                    evento=compra.evento,
                    nome_cliente=compra.nome_cliente,
                    status='EMITIDO'
                )

            compra.status = 'AGUARDANDO_NOTIFICACAO'
            compra.mensagem_erro = None
            compra.save(update_fields=['status', 'mensagem_erro', 'atualizado_em'])

            transaction.on_commit(lambda: enviar_notificacao.delay(compra.id))

    except Exception as exc:
        logger.error(f"[Ingressos] Erro na compra #{compra_id}: {exc}")
        Compra.objects.filter(id=compra_id).update(mensagem_erro=str(exc))
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        else:
            Compra.objects.filter(id=compra_id).update(status='ERRO')


@shared_task(bind=True, queue='notificacoes', max_retries=3, default_retry_delay=5)
def enviar_notificacao(self, compra_id):
    try:
        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(id=compra_id)

            if compra.status == 'CONCLUIDO':
                return

            # Idempotência: cria a notificação apenas se ainda não existir
            Notificacao.objects.get_or_create(
                compra=compra,
                defaults={
                    'destinatario': compra.email_cliente,
                    'mensagem': (
                        f"Olá {compra.nome_cliente}! Sua compra #{compra.id} para o evento "
                        f"'{compra.evento.nome}' ({compra.quantidade} ingresso(s)) foi concluída com sucesso."
                    ),
                    'status_envio': 'ENVIADO',
                }
            )

            compra.status = 'CONCLUIDO'
            compra.mensagem_erro = None
            compra.save(update_fields=['status', 'mensagem_erro', 'atualizado_em'])

    except Exception as exc:
        logger.error(f"[Notificações] Erro na compra #{compra_id}: {exc}")
        Compra.objects.filter(id=compra_id).update(mensagem_erro=str(exc))
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        else:
            Compra.objects.filter(id=compra_id).update(status='ERRO')