# La démo, expliquée au présentateur

Ce document est pour toi, en français : ce que la démo montre, comment la dérouler en
dix minutes, ce qu'elle prouve, ce qu'elle ne prouve pas, et les questions qu'elle
appelle. Le reste du dépôt est en anglais, langue de l'entretien.

## Ce que c'est

Un cas de clôture trimestrielle, « pourquoi la réserve a bougé de 420 à 437 millions »,
traité par une couche d'orchestration où :

- le **code calcule** : contrôles de données, coût du plan, soumission des runs,
  attribution pas à pas, vérification de la note ;
- le **LLM choisit et explique** : deux appels par cas. D'abord le plan : parmi dix runs
  candidats qui coûtent 124 unités de grille, avec un budget de 60, il garde ceux qui
  peuvent changer la réponse, dans un ordre attribuable, et dit pourquoi il écarte les
  autres ; la sortie structurée est bornée au catalogue. Ensuite la note citée ;
- l'**actuaire approuve** ce qui coûte ou engage : le graphe s'interrompt avant de
  soumettre les runs et reprend sur sa décision, même des jours plus tard ;
- **tout est au registre d'exécution** : appels d'outils, appels de modèle, décisions de
  politique, approbation, garde-fou ; c'est la trace vivante de l'interface et l'audit.

Le système actuariel est simulé (`app/axis_sim.py`), déterministe, avec des chiffres
synthétiques choisis pour être lisibles : 49 200 puis 50 000 contrats, quatre causes de
9.2, 6.1, 2.9 et −1.2 millions, résidu zéro.

## Dérouler la démo en dix minutes

1. **Page d'accueil** (une minute). Le métier d'abord : la question du directeur
   financier, les six étapes d'une journée d'actuaire, puis les six principes. Montrer le
   tableau des outils : chaque outil déclare son effet, sa version, son propriétaire, et
   si une approbation est requise.
2. **Page Architecture** (deux minutes). Le schéma de la couche cible, puis le tableau
   « ce que la démo implémente / ce qu'elle laisse de côté ». Dire cette phrase : « je
   préfère vous montrer un périmètre petit et honnête qu'un schéma complet et vide ».
   Puis le graphe du cas : jaune, le modèle ; bleu, l'humain ; le reste, du code.
3. **Page Démo** (cinq minutes). Ouvrir un cas. Lire la trace à voix haute pendant
   qu'elle défile : chaque appel d'outil est précédé d'une décision de politique ; les
   lectures passent, la soumission de runs demande une approbation. Le cas s'arrête :
   l'encadré bleu montre les quatre runs gardés avec leur raison, puis **les six runs
   écartés avec la raison de chacun** et les unités de grille économisées, 84 sur un
   catalogue de 124 pour un budget de 60. C'est l'écran où la valeur du LLM se voit :
   « la table de rachat est inchangée, ce run ne peut rien expliquer » ; « les deux
   avenants pèsent 0,0015 % de l'encours, sous-découper l'effet données est immatériel » ;
   « les deux runs officiels ont le même nombre de scénarios, relancer à 5 000 testerait le
   bruit, pas le mouvement ». Dire : « le code ne sait pas écarter un run ; il sait le
   chiffrer. Le choix sous budget, à partir des faits, c'est le travail du LLM, et
   l'actuaire le relit avant de payer la grille ». Approuver.
   L'exécution, l'attribution, la rédaction, puis le garde-fou : « note vérifiée, cinq
   citations, huit chiffres, tous dans le registre ». Lire la note. Montrer le tableau
   d'attribution et le résidu à zéro.
4. **Rejouer un cas en le refusant** (une minute), pour montrer que le refus est aussi
   une trace et que rien n'a été soumis.
5. **Les traces LangSmith** (une minute). Dans la trace vivante, chaque « Model call »
   porte un lien « trace » : il ouvre le run dans LangSmith, région Europe, projet
   `moodys-agentic-demo`, avec le prompt système complet, le message, la sortie
   structurée, les tokens et le coût (de l'ordre d'un centime par appel). Un cas donne
   deux traces, nommées par l'identifiant du cas et taguées `reserve-movement` : une
   jusqu'à l'approbation, une après, parce que le graphe est invoqué deux fois. Dire :
   « le registre est la source de vérité pour l'audit ; LangSmith est la fenêtre
   d'observabilité sur les mêmes événements, avec ce que le registre ne garde pas ».
6. **Le code** (une minute), si on te le demande : `app/graph.py` pour le graphe et
   l'`interrupt`, `app/registry.py` pour la politique sur chaque appel, `app/policy.py`
   pour le garde-fou de la note, `app/mcp_server.py` pour le registre en MCP,
   `app/tracing.py` pour le branchement LangSmith.

## Ce que ça prouve, et comment le dire

- **« Le modèle ne compte jamais. »** Les quatre contrôles, le coût, l'attribution, la
  vérification sont des fonctions testées (`tests/`). Si on te demande pourquoi, la
  réponse est le contexte réglementé : un chiffre doit être reproductible.
- **« L'approbation est placée là où l'effet engage. »** Les effets sont déclarés sur les
  outils, pas devinés par le graphe. Changer la politique ne change pas le graphe.
- **« Le registre est la frontière stable. »** Il parle MCP ; le runtime peut changer.
  C'est l'argument pour LangGraph aujourd'hui et pour autre chose demain.
- **« Le garde-fou est par construction. »** Le plan est une sortie structurée restreinte
  aux clés connues ; la note est refusée si un chiffre ou une source n'existe pas.
- **« Tout est rejouable. »** L'état est sauvé à chaque nœud ; la reprise après
  approbation est une reprise de checkpoint, pas une relance.

## Ce que ça ne prouve pas, à dire toi-même

Pas de vrai moteur actuariel, pas de Kubernetes, pas de suite d'évaluation, pas de
multi-client, une politique en code plutôt qu'en magasin, un seul scénario. LangSmith
trace, mais n'évalue rien encore : les jeux de cas de référence et les juges sont la
suite naturelle, et le registre d'exécution a déjà tout ce qu'il leur faut. Le tableau de la page Architecture le dit noir sur blanc. Un principal
qui annonce ses limites avant qu'on les trouve gagne du temps et de la confiance.

## Les questions qu'ils poseront probablement

- *Pourquoi un interrupt plutôt qu'une file d'approbation externe ?* Parce que l'état du
  cas est dans le checkpoint ; une file externe dupliquerait l'état. Dans une vraie
  plateforme, la notification part vers l'outil de l'actuaire, la reprise revient par
  l'API.
- *Comment évaluer ?* Le registre d'exécution porte tout : rejouer des cas de référence
  à chaque changement de prompt, d'outil ou de modèle, comparer plan, attribution,
  citations ; les notations des actuaires alimentent les métriques en ligne.
- *Et si le modèle propose un plan incomplet ?* L'attribution montre le résidu ; la note
  doit le dire ; c'est le test `test_partial_decomposition_leaves_a_residual_visible`.
- *Et s'il garde un run inutile ?* Il coûte de la grille et montre un écart nul dans la
  cascade ; l'actuaire le voit dans l'encadré avant d'approuver et peut refuser. Les six
  runs secondaires du catalogue ne peuvent pas changer la réponse, c'est le test
  `test_secondary_runs_cannot_change_the_answer`.
- *Pourquoi le planificateur tombe-t-il juste ?* Parce qu'il reçoit, à côté de chaque run
  candidat, le fait rassemblé qui dit s'il peut compter : hypothèse changée ou non,
  doublons déjà exclus, part des avenants dans l'encours, nombre de scénarios des runs
  officiels. Des faits, pas des conseils : la conclusion est la sienne, et elle est
  bornée par le schéma de sortie.
- *Pourquoi OpenAI ici ?* Le fournisseur est une variable de configuration ; c'est la
  clé qui était disponible. Changer `LLM_PROVIDER` et `LLM_MODEL` suffit.
- *Coût ?* Deux appels par cas, quelques milliers de tokens ; le compute simulé est
  budgété par cas et refusé avant soumission s'il dépasse.

## Exploitation

- Production : `https://moodys.sitems.org`, conteneur `moodys_app` sur le réseau
  `edge_itdoc`, vhost dans `sitesv2`, runbook dans `deploy/ovh/RUNBOOK.md`.
- Les cas et le registre vivent dans le volume `moodys_demo-data` ; un `docker compose
  down -v` les efface, ce qui est voulu pour repartir propre avant une présentation.
- La clé OpenAI est dans `/srv/moodys/.env` sur le serveur, jamais dans le dépôt.
- La clé LangSmith aussi, avec `LANGSMITH_TRACING=true` et l'endpoint Europe
  `https://eu.api.smith.langchain.com`. Le compte LangSmith est le tien ; les traces
  sont visibles sur https://eu.smith.langchain.com, projet `moodys-agentic-demo`.
