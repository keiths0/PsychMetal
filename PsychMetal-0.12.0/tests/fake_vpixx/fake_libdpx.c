/* A stand-in for VPixx's libdpx, for PsychMetal's tests only: the eleven functions
 * PsychMetalVPixx.h calls, on a PROPixx held in memory. It is not VPixx's code
 * and talks to no hardware. Built by the tests (cc -shared) and loaded through
 * PSYCHMETAL_LIBDPX, the same way the real library is.
 *
 * PM_FAKE_LIBDPX configures the device, read at DPxOpen whenever it has changed:
 * comma-separated key=value from ready, propixx, controller, awake, program (the
 * register value, e.g. 0x50), stubborn (refuses program changes), plus any other
 * key (a counter, say) to force a reset to the defaults and the given values.
 * Defaults: a ready PROPixx, awake, in RGB (0x00). PM_FAKE_LIBDPX_LOG, if set, is
 * a file each call's name is appended to.
 *
 * SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int ready, propixx, controller, awake, program, stubborn, opened;
static int pendingAwake = -1, pendingProgram = -1;
static char applied[512] = "\001";

static void called(const char *name) {
    const char *path = getenv("PM_FAKE_LIBDPX_LOG");
    if (!path || !*path) return;
    FILE *f = fopen(path, "a");
    if (f) { fprintf(f, "%s\n", name); fclose(f); }
}

static void configure(void) {
    const char *c = getenv("PM_FAKE_LIBDPX");
    if (!c) c = "";
    if (strcmp(c, applied) == 0) return;
    snprintf(applied, sizeof applied, "%s", c);
    ready = 1; propixx = 1; controller = 0; awake = 1; program = 0x00; stubborn = 0;
    pendingAwake = pendingProgram = -1;
    char copy[512];
    snprintf(copy, sizeof copy, "%s", c);
    for (char *item = strtok(copy, ","); item; item = strtok(NULL, ",")) {
        char key[64];
        char value[64];
        if (sscanf(item, "%63[^=]=%63s", key, value) != 2) continue;
        int v = (int)strtol(value, NULL, 0);
        if (!strcmp(key, "ready")) ready = v;
        else if (!strcmp(key, "propixx")) propixx = v;
        else if (!strcmp(key, "controller")) controller = v;
        else if (!strcmp(key, "awake")) awake = v;
        else if (!strcmp(key, "program")) program = v;
        else if (!strcmp(key, "stubborn")) stubborn = v;
    }
}

void DPxOpen(void) { configure(); called("DPxOpen"); opened = 1; }
void DPxClose(void) { called("DPxClose"); opened = 0; }
int DPxIsReady(void) { called("DPxIsReady"); return opened && ready; }
int DPxIsPropixx(void) { called("DPxIsPropixx"); return opened && ready && propixx; }
int DPxIsPropixxCtrl(void) { called("DPxIsPropixxCtrl"); return opened && ready && controller; }
int DPxIsPPxAwake(void) { called("DPxIsPPxAwake"); return awake; }
void DPxSetPPxAwake(void) { called("DPxSetPPxAwake"); pendingAwake = 1; }
void DPxSetPPxSleep(void) { called("DPxSetPPxSleep"); pendingAwake = 0; }
int DPxGetPPxDlpSeqPgrm(void) { called("DPxGetPPxDlpSeqPgrm"); return program; }
void DPxSetPPxDlpSeqPgrm(int p) { called("DPxSetPPxDlpSeqPgrm"); pendingProgram = p; }
void DPxUpdateRegCache(void) {
    called("DPxUpdateRegCache");
    if (!opened) return;
    if (pendingAwake >= 0) awake = pendingAwake;
    if (pendingProgram >= 0 && !stubborn) program = pendingProgram;
    pendingAwake = pendingProgram = -1;
}
