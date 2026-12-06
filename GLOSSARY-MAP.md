# Glossary Map

## Contexts

- [Ambrosia](./apps/diet/GLOSSARY.md): the diet app, what you eat against your targets
- [Talon](./apps/gym/GLOSSARY.md): the gym app, your training plan, workouts and weigh-ins

## Relationships

- **Talon → Ambrosia**: Ambrosia reads Talon's training plan for training and rest days, its workouts for the water a finished **Talon workout** adds, and your weigh-ins for the bulk or cut check. It never changes any of them.
- **Talon and Ambrosia**: "workout" and "finish" mean different things in each. Talon's Finish ends a workout, Ambrosia's Finish meal sets a **Finish time**.
- **Talon and Ambrosia**: each has its own **Settings file** and **Own settings**, the same idea with different values.
