"""Pagination par défaut de l'API.

Sans pagination, `GET /api/utilisateurs/` sérialise toute la table : la mémoire
du serveur et le temps de réponse croissent linéairement avec les données, ce qui
constitue un vecteur de déni de service applicatif.
"""
from rest_framework.pagination import PageNumberPagination


class PaginationStandard(PageNumberPagination):
    page_size = 25
    page_size_query_param = 'taille_page'
    max_page_size = 100
