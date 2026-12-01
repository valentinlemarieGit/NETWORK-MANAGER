"""Erreurs métier. L'interface les intercepte pour afficher un message clair à l'utilisateur."""


class DomainError(Exception):
    """Base de toutes les erreurs métier."""


class NotFoundError(DomainError):
    """L'objet demandé n'existe pas (ou plus)."""


class ConflictError(DomainError):
    """L'opération contredit une règle d'intégrité (ex. supprimer un site qui contient des réseaux)."""


class ValidationError(DomainError):
    """Une ou plusieurs saisies sont invalides.

    errors associe le nom du champ à son message, ex. {"cidr": "Notation CIDR invalide"} :
    le formulaire peut ainsi afficher chaque message sous le bon champ.
    """

    def __init__(self, errors: dict[str, str]) -> None:
        self.errors = errors
        super().__init__(" ; ".join(f"{field} : {message}" for field, message in errors.items()))
