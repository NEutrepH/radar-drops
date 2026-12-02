# Radar

Chaque matin vers 6 h, le radar lit une soixantaine de boutiques et publie une page à ouvrir sur le téléphone :

- **Cette semaine** : les drops, restocks et ventes annoncés pour les 7 prochains jours, avec l'heure quand elle est donnée. Les dates viennent de quatre sources : le bandeau du site, les pages de drop, le journal de la marque et les newsletters.
- **À surveiller** : boutique fermée par mot de passe (drop imminent), pièces en ligne mais pas encore en vente.
- **Sorti ces dernières 36 heures** et **restocks**.
- **Affaires pour toi** : hauts et vestes en XL à 20 € maximum. Une rubrique « presque » réunit les pièces de 20 à 40 € remisées d'au moins 50 %.
- **À revendre** : pièces dont le prix d'origine × la cote de la marque laisse une marge (estimation à vérifier sur Vinted).

Page : https://neutreph.github.io/radar-drops/ (à ajouter sur l'écran d'accueil depuis Safari).

## Réglages et marques

Tout est dans [marques.yaml](marques.yaml) : taille, prix max, rayon, et les trois listes de boutiques (marques à drops, marques quali, revendeurs). Les marques acceptées chez les revendeurs sont dans `marques_quali`, chacune avec sa cote de revente.

## Lancer à la main

```bash
pip install -r requirements.txt
python3 -m radar --open            # tout, puis ouvre la page
python3 -m radar --only noclout    # une seule boutique
python3 -m radar --no-mail         # sans Gmail
python3 -m radar.render            # reconstruit la page depuis out/data.json
python3 -m unittest discover -s tests -t .
```

Dans le cloud : GitHub Actions lance `.github/workflows/radar.yml` tous les jours (6 h 07 à Paris), puis publie la page. On peut aussi le lancer depuis l'onglet Actions (« Run workflow ») ou avec `gh workflow run radar.yml`.

## Newsletters (facultatif)

1. Inscris-toi aux newsletters des marques avec ton Gmail.
2. Crée un mot de passe d'application Google : https://myaccount.google.com/apppasswords (la validation en deux étapes doit être active).
3. Range-le dans les secrets du dépôt :

```bash
gh secret set GMAIL_USER --repo NEutrepH/radar-drops
gh secret set GMAIL_APP_PASSWORD --repo NEutrepH/radar-drops
```

Facultatif : `ANTHROPIC_API_KEY` pour que Claude lise les newsletters (plus fiable que les règles, quelques centimes par semaine), et `MASK_NAMES` (ton prénom, séparé par des virgules) pour l'effacer des titres par précaution.

Ce qui sort d'un mail vers la page publique : la marque, le type d'annonce, la date, l'heure, un titre nettoyé et le site de la marque. Jamais l'objet brut, les liens du mail (ils contiennent un identifiant de suivi) ni les codes promo.

## Limites voulues

- Un délai entre deux requêtes sur un même site, des reprises en cas de 429. Devant un contrôle anti-robot, le radar s'arrête et note la boutique « bloquée ».
- Instagram n'est pas lu (pas d'accès automatique autorisé). La page donne le lien du compte de chaque marque.
- Le radar n'achète rien. Pour un drop qui t'intéresse, le bouton « Préparer l'achat » copie une demande à coller dans Claude, qui prépare un bot dédié (comme pour Noclout).
