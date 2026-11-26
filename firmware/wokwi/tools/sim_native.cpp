// Host runner: drives the SAME model/CLI code as the firmware and prints the JSON lines the ESP32 would emit.
// Usage: sim_native [--seed N] [--seconds S] [--rate-ms MS] [--profile ID] [--script "cmd;cmd@t;..."]
//   script items are "<time_s>:<command>" separated by ';', e.g. "0:start;10:mode cruise;30:fault misfire"
// Used by tests (tools/gen_dataset.py) and to produce reproducible datasets without hardware.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config.h"
#include "ecu_model.h"

int main(int argc, char** argv) {
  uint32_t seed = 1; double seconds = 60; uint32_t rate = VECU_REPORT_MS; const char* profile = nullptr; const char* script = "";
  for (int i = 1; i < argc; ++i) {
    if (!strcmp(argv[i], "--seed") && i + 1 < argc) seed = (uint32_t)atol(argv[++i]);
    else if (!strcmp(argv[i], "--seconds") && i + 1 < argc) seconds = atof(argv[++i]);
    else if (!strcmp(argv[i], "--rate-ms") && i + 1 < argc) rate = (uint32_t)atol(argv[++i]);
    else if (!strcmp(argv[i], "--profile") && i + 1 < argc) profile = argv[++i];
    else if (!strcmp(argv[i], "--script") && i + 1 < argc) script = argv[++i];
    else { fprintf(stderr, "bad arg %s\n", argv[i]); return 2; }
  }
  vecu::Ecu ecu(seed, profile ? vecu::findProfile(profile) : nullptr);
  vecu::CliContext ctx = {rate, true, 0, false, false};
  char out[1024], reply[1024];

  struct Cmd { double t; char text[64]; bool done; } cmds[64]; int nc = 0;
  char* dup = strdup(script);
  for (char* it = strtok(dup, ";"); it && nc < 64; it = strtok(nullptr, ";")) {
    char* colon = strchr(it, ':'); if (!colon) continue;
    *colon = 0; cmds[nc].t = atof(it); strncpy(cmds[nc].text, colon + 1, 63); cmds[nc].text[63] = 0; cmds[nc].done = false; ++nc;
  }
  uint32_t seq = 0; double t = 0, nextReport = 0; const double dt = VECU_PHYSICS_MS / 1000.0;
  while (t < seconds) {
    for (int i = 0; i < nc; ++i)
      if (!cmds[i].done && t >= cmds[i].t) { cmds[i].done = true; vecu::handleCommand(ecu, ctx, cmds[i].text, reply, sizeof reply); if (reply[0]) fputs(reply, stderr); }
    ecu.step((float)dt);
    t += dt;
    if (t >= nextReport) {
      nextReport += rate / 1000.0;
      if (vecu::toJson(ecu, seq++, (uint32_t)(t * 1000), VECU_DEVICE_ID, out, sizeof out)) puts(out);
      else { fputs("json overflow\n", stderr); return 1; }
    }
  }
  free(dup);
  return 0;
}
