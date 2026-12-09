from django.contrib import admin
from .models import Evento, Compra, Ingresso, Notificacao


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    list_display = ('nome', 'local', 'data_horario', 'valor_unitario', 'quantidade_disponivel', 'quantidade_total', 'status')
    list_filter = ('status',)


@admin.register(Compra)
class CompraAdmin(admin.ModelAdmin):
    list_display = ('id', 'nome_cliente', 'evento', 'quantidade', 'valor_total', 'status', 'criado_em')
    list_filter = ('status', 'evento')


@admin.register(Ingresso)
class IngressoAdmin(admin.ModelAdmin):
    list_display = ('codigo_unico', 'compra', 'evento', 'nome_cliente', 'data_emissao', 'status')


@admin.register(Notificacao)
class NotificacaoAdmin(admin.ModelAdmin):
    list_display = ('compra', 'destinatario', 'data_envio', 'status_envio')