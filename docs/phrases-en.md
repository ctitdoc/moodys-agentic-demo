# Les phrases en anglais pour l'entretien

Les tournures suggérées le 06/12/2026 pour dire la démo en anglais, à partir des
termes qui posaient question. Le reste de la préparation est dans
`presentation-fr.md`.

## Le diff des hypothèses

Ce que l'outil `assumptions.diff` rend dans la partie « changed » :

| Clé | En anglais | En français | Ce que c'est |
|---|---|---|---|
| `curve_10y` : 0.0312 → 0.0274 | the 10-year risk-free rate | le taux sans risque à 10 ans | Un seul nombre, le point à dix ans de la courbe ; c'est le taux avec lequel on actualise |
| `discount_curve` : EIOPA-2026-09-30 → EIOPA-2026-12-31 | the risk-free curve | la courbe des taux sans risque | L'ensemble des taux par maturité, publié par l'EIOPA chaque fin de mois ; le taux à 10 ans en est un point |

Trois façons de nommer `curve_10y`, de la plus idiomatique à la plus précise :

- **the 10-year risk-free rate** : la tournure de la note de marché MKT-2026-12, la plus courante en assurance vie ;
- **the 10-year point of the risk-free curve** : la plus précise, elle dit que c'est un point d'une courbe ;
- **the 10-year discount rate** : juste aussi, elle insiste sur l'usage, actualiser.

Au singulier et avec un trait d'union : *10-year*, jamais *10 years rates*.

À dire en une phrase :

> *`curve_10y` is the 10-year point of the risk-free curve, the rate we discount with;
> it fell from 3.12 to 2.74 percent.*

« Sans risque » : le taux auquel on prête à un emprunteur qui ne fera jamais défaut,
en pratique les emprunts d'État de la zone euro et les swaps, ajustés par le
régulateur. C'est la référence pour actualiser les engagements d'assurance, parce
que la réserve ne doit pas dépendre du risque que l'assureur prend sur ses placements.

## « Informatiser un scénario métier »

Ni *informatize*, qui n'existe pas, ni *computerize*, qui date. Selon l'intention :

- **automate a business scenario** : la machine fait ce que l'actuaire faisait à la main ; le mot de l'offre ;
- **implement a business scenario** : neutre, « mettre en œuvre », côté développeur ;
- **turn a business scenario into a workflow**, ou **into a case graph** : concret pour la démo, puisque c'est un graphe LangGraph ;
- **orchestrate a business scenario** : plusieurs outils et un humain s'enchaînent sous gouvernance ; le vocabulaire de l'équipe.

Phrase d'ouverture de la démo :

> *I took one business scenario, the quarter-end reserve movement, and automated it
> as a governed case graph.*

## Taux de placement, et pourquoi ce n'est pas le taux sans risque

« Taux de placement » se dit **investment yield**, ou **return on investments**, ou
**rate of return on assets**. C'est ce que la compagnie gagne réellement sur les actifs
dans lesquels elle a placé les primes : obligations, actions, immobilier.

Ce n'est pas le taux du diff. Le **risk-free rate** est une référence de marché que le
régulateur impose pour calculer la réserve, indépendante des placements de la
compagnie. Deux assureurs aux portefeuilles d'actifs très différents actualisent leurs
engagements avec la même courbe EIOPA. C'est voulu : la réserve mesure ce que l'on
doit, pas ce que l'on espère gagner.

L'écart entre les deux est un autre sujet, la **marge financière**, en anglais
**investment margin** ou **spread over risk-free** : si la compagnie place à 3,5 % et
actualise à 2,74 %, la différence est un gain attendu, qui ne réduit pas la réserve
best estimate.

À dire si la question vient :

> *The curve is the regulator's risk-free curve, not our investment yield. Reserves are
> discounted at risk-free by design; what we actually earn on assets is a separate
> matter, the investment margin.*

## LangGraph vu depuis un moteur de BPM

Le nœud `gate` n'est pas un terme LangGraph, où les mots sont *interrupt* et
*human-in-the-loop*. En BPMN 2.0 il se modélise en deux éléments : une **User Task**
« approve the investigation plan », dans le couloir de l'actuaire, puis une **Exclusive
Gateway** « approved ? » vers la soumission des runs ou vers un End Event. *Gateway*
désigne le branchement, pas l'étape humaine.

Le reste du graphe : les appels d'outils et au LLM sont des **Service Tasks**, la règle
d'exclusion et la vérification de la note des **Business Rule Tasks**, les deux sorties
conditionnelles des **Exclusive Gateways**.

La correspondance avec un moteur de BPM :

| LangGraph | Moteur de BPM |
|---|---|
| state | le jeu de variables de l'instance, persisté à chaque pas |
| thread_id | l'identifiant d'instance |
| checkpoint après chaque nœud | la persistance du jeton |
| interrupt | l'état d'attente sur une User Task, aucun fil tenu |
| Command(resume=decision) | « complete task » avec ses variables de sortie |

Ce que LangGraph apporte, une fois la roue reconnue : un moteur en bibliothèque, sans
serveur ni base, bon pour un prototype ; la sortie structurée, le streaming et les traces
câblés à l'appel du LLM ; les boucles d'agent en trois arêtes. Ce qu'un moteur de BPM a
et qu'il n'a pas : le modeleur lu par le métier, la liste de tâches affectées par rôle,
les délais et escalades, les versions de processus avec migration des instances en
cours, l'historique d'audit standard.

À dire :

> *I have shipped on a BPM engine. The LangGraph state is a process instance's dataset,
> the interrupt is a user task wait state, the checkpointer is instance persistence. The
> wheel is known; what is new is the tooling around the model call and the ease of agent
> loops. What a BPM engine has and LangGraph does not, task lists, escalation, process
> versioning, is what your governed orchestration layer will have to build around it.*

Et pour le nœud lui-même : « *the gate node, where the graph interrupts for the
actuary's approval; in BPMN terms, a user task followed by an exclusive gateway.* »

## Compensation et saga : ce que LangGraph ne fait pas

Un moteur de BPM avancé exécute la **transaction sub-process** et les **compensation
events** de BPMN 2.0 : chaque tâche qui modifie un système tiers déclare sa tâche de
compensation, jouée en ordre inverse si une étape suivante échoue. C'est le motif
**saga** : pas de transaction distribuée verrouillante, une annulation métier par étape,
avec reprise après panne au milieu de la compensation.

LangGraph n'a rien de tel : une politique de retry par nœud, et le checkpoint pour
rejouer depuis le dernier nœud réussi. Rejouer n'est pas défaire : une écriture faite
au nœud 3 reste si le nœud 5 échoue. L'état du graphe est cohérent, le monde extérieur
ne l'est pas.

Dans la démo, ça se raccroche au registre d'outils, où chaque outil déclare déjà son
effet : c'est là que déclarer l'action compensatoire des effets écriture et
publication, et le ledger donne l'ordre dans lequel les jouer. La couche cible devrait
l'avoir ; la démo ne l'a pas, à dire dans les limites.

À dire :

> *LangGraph replays, it does not undo. For tools with write or publish effects, the
> registry should carry the compensating action and the ledger gives the order to run
> them in. That is a saga, and it belongs to the orchestration layer, not to the graph
> runtime.*

## Ledger

**Ledger** est le grand livre de la comptabilité : le registre où chaque écriture est
ajoutée dans l'ordre et jamais modifiée. Dans la démo c'est le **registre
d'exécution** : la table en ajout seul où chaque appel d'outil, appel du LLM, décision
de politique, approbation et vérification est écrit. À dire *execution ledger*, ou
*audit ledger* si l'interlocuteur pense conformité. Ne pas dire *log* : un log se
tourne et s'efface, un ledger fait foi.
