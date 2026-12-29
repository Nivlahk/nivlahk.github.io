/* Links against id Software's unmodified p_doors.c. Sets up real Doom structs, and stubs the two functions
   EV_DoLockedDoor calls so that every call and its arguments are recorded. */
#include <stdio.h>
#include <string.h>
#include "doomdef.h"
#include "p_local.h"
#include "dstrings.h"
#include "sounds.h"
long rec[16]; int nrec;
static line_t line; static mobj_t thing; static player_t player;
int EV_DoDoor(line_t *l, vldoor_e t) { rec[nrec++] = 1; rec[nrec++] = l == &line; rec[nrec++] = t; return 100 + t; }
void S_StartSound(void *o, int s) { rec[nrec++] = 2; rec[nrec++] = o == 0; rec[nrec++] = s; }
#define N 47
#define TOTAL (N * 64 + N)
long args[3];
void __attribute__((noinline)) setup(long k) {
    memset(rec, 0, sizeof rec); nrec = 0; memset(&line, 0, sizeof line); memset(&thing, 0, sizeof thing); memset(&player, 0, sizeof player);
    int special = 95 + k % N, cards = k / N;
    line.special = special;
    if (cards < 64) { thing.player = &player; for (int i = 0; i < NUMCARDS; i++) player.cards[i] = cards >> i & 1; }
    args[0] = (long)&line; args[1] = k % 7; args[2] = (long)&thing;
}
int EV_DoLockedDoor(line_t *, vldoor_e, mobj_t *);
long __attribute__((noinline)) finish(long ret) {          /* everything the function could have changed, as one number */
    unsigned long h = 1469598103934665603ul;
#define MIX(p, n) for (int i = 0; i < (int)(n); i++) h = (h ^ ((unsigned char *)(p))[i]) * 1099511628211ul
    MIX(&ret, 4); MIX(rec, sizeof rec); MIX(&line, sizeof line); MIX(&thing, sizeof thing); MIX(&player, sizeof player);
    return h;
}
int main() { for (long k = 0; k < TOTAL; k++) { setup(k); int r = EV_DoLockedDoor((line_t *)args[0], args[1], (mobj_t *)args[2]); printf("%ld %d %ld\n", finish(r), r, rec[0]); } }
