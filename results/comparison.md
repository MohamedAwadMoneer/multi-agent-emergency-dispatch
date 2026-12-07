# Dynamic ACO agent vs Static Dijkstra baseline

Seeds: 42, 43, 44, 45, 46. Times are minutes from dispatch to hospital arrival.

| Scenario | Runs | ACO (min) | Dijkstra (min) | Time saved | ACO arrived | Dijkstra arrived | Dijkstra valid | ACO re-routes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| road_closure | 5 | 11.89 | None | n/a | 5/5 | 0/5 | 0/5 | 1 |
| hospital_full | 5 | 12.53 | 7.33 | -71.5 | 5/5 | 5/5 | 0/5 | 1 |
| rush_hour | 5 | 7.72 | 12.5 | 34.3 | 5/5 | 5/5 | 5/5 | 0.8 |

`Dijkstra valid` counts arrivals at a hospital that still had a bed.
