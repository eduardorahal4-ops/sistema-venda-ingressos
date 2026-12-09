import uuid
from django.db import models
from django.core.exceptions import ValidationError


class Evento(models.Model):
    STATUS_CHOICES = [
        ('ATIVO', 'Ativo'),
        ('ESGOTADO', 'Esgotado'),
        ('CANCELADO', 'Cancelado'),
    ]

    nome = models.CharField(max_length=200)
    descricao = models.TextField()
    local = models.CharField(max_length=200)
    data_horario = models.DateTimeField()
    valor_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    quantidade_total = models.PositiveIntegerField()
    quantidade_disponivel = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ATIVO')

    def save(self, *args, **kwargs):
        if self.quantidade_disponivel > self.quantidade_total:
            raise ValidationError("A quantidade disponível não pode ser maior que a total.")
        if self.quantidade_disponivel == 0 and self.status == 'ATIVO':
            self.status = 'ESGOTADO'
        elif self.quantidade_disponivel > 0 and self.status == 'ESGOTADO':
            self.status = 'ATIVO'
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nome} ({self.quantidade_disponivel}/{self.quantidade_total})"


class Compra(models.Model):
    STATUS_CHOICES = [
        ('AGUARDANDO_PAGAMENTO', 'Aguardando Pagamento'),
        ('PROCESSANDO_PAGAMENTO', 'Processando Pagamento'),
        ('PAGAMENTO_APROVADO', 'Pagamento Aprovado'),
        ('PAGAMENTO_RECUSADO', 'Pagamento Recusado'),
        ('EMITINDO_INGRESSOS', 'Emitindo Ingressos'),
        ('AGUARDANDO_NOTIFICACAO', 'Aguardando Notificação'),
        ('CONCLUIDO', 'Concluído'),
        ('ERRO', 'Erro'),
    ]

    codigo = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    nome_cliente = models.CharField(max_length=200)
    email_cliente = models.EmailField()
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name='compras')
    quantidade = models.PositiveIntegerField()
    valor_total = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='AGUARDANDO_PAGAMENTO')
    
    # Campos auxiliares para rastreabilidade, idempotência e simulação de falhas
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    estoque_devolvido = models.BooleanField(default=False)
    forcar_recusa_pagamento = models.BooleanField(default=False)
    simular_falha_temporaria = models.BooleanField(default=False)
    mensagem_erro = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Compra #{self.id} - {self.nome_cliente} ({self.status})"


class Ingresso(models.Model):
    STATUS_CHOICES = [
        ('EMITIDO', 'Emitido'),
        ('UTILIZADO', 'Utilizado'),
        ('CANCELADO', 'Cancelado'),
    ]

    codigo_unico = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name='ingressos')
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name='ingressos')
    nome_cliente = models.CharField(max_length=200)
    data_emissao = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='EMITIDO')

    def __str__(self):
        return f"Ingresso {self.codigo_unico} - {self.nome_cliente}"


class Notificacao(models.Model):
    compra = models.OneToOneField(Compra, on_delete=models.CASCADE, related_name='notificacao')
    destinatario = models.EmailField()
    mensagem = models.TextField()
    data_envio = models.DateTimeField(auto_now_add=True)
    status_envio = models.CharField(max_length=30, default='ENVIADO')

    def __str__(self):
        return f"Notificação Compra #{self.compra.id} -> {self.destinatario}"