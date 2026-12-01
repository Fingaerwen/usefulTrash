# Finish times sync, the phone sets the cooking reminder

Your finish times are kept in the cloud like the food you log, so the PC view shows them and can finish a meal too. The phone sets the cooking reminder itself from them, with no server sending it, so a meal finished on the PC moves the phone's reminder the next time Ambrosia opens there.

## Considered Options

- Finish times on the phone only: no cloud table, but the PC view couldn't show or set them.
- A push from a server (Firebase): a finish on the PC would reach the phone at once, but it needs a server and a push service your data goes through.
