# Glossary Map

## Contexts

- [Ambrosia](./apps/diet/GLOSSARY.md): the diet app, what you eat against your targets
- Talon (`apps/gym`): the gym app, your training plan, workouts and weigh-ins. Its glossary, `apps/gym/GLOSSARY.md`, comes the first time one of its words is settled.

## Relationships

- **Talon → Ambrosia**: Ambrosia reads Talon's training plan for training and rest days, its workouts for the water a finished **Talon workout** adds, and your weigh-ins for the bulk or cut check. It never changes any of them.
- **Talon and Ambrosia**: "workout" and "finish" mean different things in each. Talon's Finish ends a workout, Ambrosia's Finish meal sets a **Finish time**.
