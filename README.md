# Ogame_v9

## Contexte

Ogame est un jeu web crée il y a plus d'une dizaine d'années.
L'entreprise Gameforge autorise la création d'add-ons, de script et de sites web autour de son jeu.

Toutefois, suite à leur dernière grande mise à jour majeure, la plupart des extensions autorisées sont devenues obsolètes.

Par conséquent, j'ai proposé un dashboard streamlit permettant d'aider les joueurs avec cette mise à jour.

## Lien 

[Plateforme streamlit](https://ogamev10.streamlit.app/)

## Ressources

- Streamlit
- Pandas
- Numpy
- Plotly express


## Fonctionnalités

- **Lootbox** calcule combien de boîtes de métal acheter pour financer un ou plusieurs bâtiments et recherches, formes de vie comprises. Chaque boîte coûte **60 000 AM**, hors appels au marchand.
  - Saisis le métal reçu par boîte et ajuste les taux de cristal et de deutérium pour 3 unités de métal.
  - Dans **Ressources disponibles**, indique tes stocks de métal, de cristal et de deutérium. Chaque champ vide vaut zéro. Le calcul déduit les stocks une seule fois du total des objectifs et utilise le métal restant pour les échanges.
  - Indique le niveau visé. Si tu veux monter plusieurs niveaux, précise aussi ton niveau actuel. La quantité correspond au nombre de fois où tu souhaites réaliser cette amélioration.
  - Le nombre de lootboxes à acheter et leur coût total en AM apparaissent sous les objectifs. Le tableau indique les quantités manquantes et le métal à échanger pour obtenir le cristal et le deutérium nécessaires.
  - L’import facultatif d’un export JSON OGLight regroupe les niveaux de départ des bâtiments classiques et reprend une seule fois les recherches du compte. Les objectifs FdV et les réductions se saisissent à la main.

- Calcul du cout d'un batiment ou d'une recherche de la nouvelle version, en prenant en compte les réductions de constructions possibles que peuvent obtenir les joueurs.

 <p align="center">
  <img width="1000" height="500" src="https://i.imgur.com/5G3nfPP.png">
</p>
 <p align="center">
  <img width="1000" height="500" src="https://i.imgur.com/sBkmpVQ.png">
</p>

- Statistiques sur la population obtenable depuis cette mise à jour

 <p align="center">
  <img width="1000" height="400" src="https://i.imgur.com/a6lfb2v.png">
</p>
 <p align="center">
  <img width="1000" height="500" src="https://i.imgur.com/8031Qlz.png">
</p>

- Calcul des réductions de coûts obtenables

 <p align="center">
  <img width="1000" height="500" src="https://i.imgur.com/uohyatL.png">
</p>

- Choix des technologies disponibles

 <p align="center">
  <img width="1000" height="500" src="https://i.imgur.com/p3DXh8Q.png">
</p>

- Calculateurs d'expeditions

 <p align="center">
  <img width="1000" height="500" src="https://i.imgur.com/2UX6e9v.png">
</p>

 <p align="center">
  <img width="1000" height="500" src="https://i.imgur.com/GVaxlN9.png">
</p>


