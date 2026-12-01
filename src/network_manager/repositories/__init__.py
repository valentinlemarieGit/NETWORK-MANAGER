"""Accès aux données : une classe par table, seul endroit de l'application qui contient du SQL.

Les repositories ne valident rien et ne gèrent pas les transactions : c'est le rôle des
services. Les paramètres sont toujours passés avec « ? » (requêtes paramétrées), jamais
concaténés dans le texte SQL : c'est ce qui protège contre les injections SQL.
"""

NOW_SQL = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"
