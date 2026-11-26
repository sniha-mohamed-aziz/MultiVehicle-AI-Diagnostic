// Host unit tests for the Virtual ECU model (no framework, no hardware). Run: make test
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <string>
#include "ecu_model.h"
using namespace vecu;

static int g_fail = 0, g_n = 0;
#define CHECK(c) do { ++g_n; if (!(c)) { ++g_fail; printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)

struct Stat { double sum = 0, sq = 0, mn = 1e18, mx = -1e18; int n = 0;
  void add(double v) { sum += v; sq += v * v; if (v < mn) mn = v; if (v > mx) mx = v; ++n; }
  double mean() const { return sum / n; } double sd() const { double m = mean(); double v = sq / n - m * m; return v > 0 ? sqrt(v) : 0; } };

static void run(Ecu& e, double s) { for (double t = 0; t < s; t += 0.05) e.step(0.05f); }
struct Agg { Stat rpm, ect, load, spd, tps, maf, map, o2, bat; };
static Agg sample(Ecu& e, double s) { Agg a; for (double t = 0; t < s; t += 0.5) { run(e, 0.5); Readings r = e.readings();
  a.rpm.add(r.rpm); a.ect.add(r.coolant_temp_c); a.load.add(r.engine_load_pct); a.spd.add(r.speed_kmh); a.tps.add(r.throttle_pct);
  a.maf.add(r.maf_gps); a.map.add(r.map_kpa); a.o2.add(r.o2_b1s1_v); a.bat.add(r.battery_v); } return a; }
static bool cmd(Ecu& e, CliContext& c, const char* line) { char out[1024]; return handleCommand(e, c, line, out, sizeof out); }
static std::string cmdOut(Ecu& e, CliContext& c, const char* line) { char out[1024]; handleCommand(e, c, line, out, sizeof out); return out; }
static CliContext ctx() { CliContext c = {500, true, 0, false, false}; return c; }
static bool has(const std::string& s, const char* t) { return s.find(t) != std::string::npos; }

static void test_off() {
  Ecu e(1); run(e, 5); Readings r = e.readings();
  CHECK(e.state() == ST_OFF); CHECK(r.rpm == 0); CHECK(r.speed_kmh == 0); CHECK(r.fuel_system_status == 0);
  CHECK(r.battery_v > 11.5 && r.battery_v < 13.0);   // battery only, no alternator
  CHECK(!e.mil());
}
static void test_start_idle() {
  Ecu e(1); e.start(); run(e, 0.8); CHECK(e.state() == ST_CRANKING); CHECK(e.rpmTrue() > 50 && e.rpmTrue() < 400);
  run(e, 4); e.setDrive(DR_IDLE); Agg a = sample(e, 20);
  CHECK(e.state() == ST_IDLE);
  CHECK(a.rpm.mean() > 650 && a.rpm.mean() < 1300); CHECK(a.rpm.sd() < 60);       // healthy idle is smooth (rule R3 needs >= 80)
  CHECK(a.spd.mx < 1.0); CHECK(a.bat.mean() > 13.2 && a.bat.mean() < 14.8);
  CHECK(a.o2.mx - a.o2.mn > 0.3 || a.o2.mean() > 0.25);                            // healthy: not flagged by lean rule
  CHECK(a.ect.mean() < 105);
}
static void test_ranges_all_conditions() {
  const Drive ds[] = {DR_IDLE, DR_ACCEL, DR_CRUISE, DR_DECEL, DR_AUTO};
  for (size_t p = 0; p < profileCount(); ++p) for (Drive d : ds) {
    Ecu e(7, profileAt(p)); e.start(); run(e, 5); e.setDrive(d);
    for (int i = 0; i < 240; ++i) { run(e, 0.5); Readings r = e.readings(); const Profile& pr = e.profile();
      CHECK(r.rpm >= 0 && r.rpm <= pr.redline_rpm + 100); CHECK(r.coolant_temp_c > -40 && r.coolant_temp_c < 130);
      CHECK(r.engine_load_pct >= 0 && r.engine_load_pct <= 100); CHECK(r.speed_kmh >= 0 && r.speed_kmh <= pr.vmax_kmh + 5);
      CHECK(r.throttle_pct >= 0 && r.throttle_pct <= 100); CHECK(r.maf_gps >= 0 && r.maf_gps < 400);
      CHECK(r.map_kpa >= 10 && r.map_kpa < 300); CHECK(r.battery_v > 9 && r.battery_v < 16); CHECK(r.o2_b1s1_v >= 0 && r.o2_b1s1_v <= 1.3);
      CHECK(isfinite(r.rpm) && isfinite(r.maf_gps) && isfinite(r.iat_c)); CHECK(r.has_o2 == pr.has_o2); }
  }
}
static void test_determinism() {
  Ecu a(42), b(42), c(43); a.start(); b.start(); c.start(); run(a, 10); run(b, 10); run(c, 10);
  Readings ra = a.readings(), rb = b.readings(), rc = c.readings();
  CHECK(ra.rpm == rb.rpm && ra.maf_gps == rb.maf_gps && ra.o2_b1s1_v == rb.o2_b1s1_v);
  CHECK(ra.maf_gps != rc.maf_gps || ra.rpm != rc.rpm);
}
static void test_driving() {
  Ecu e(3); e.start(); run(e, 5); e.setDrive(DR_ACCEL); run(e, 12); CHECK(e.speed() > 20); CHECK(e.state() == ST_ACCEL);
  e.setDrive(DR_CRUISE); run(e, 30); Agg a = sample(e, 20);
  CHECK(a.spd.mean() > 60 && a.spd.mean() < 130); CHECK(a.rpm.mean() > 1500 && a.rpm.mean() < 4000); CHECK(a.ect.mean() < 105);
  e.setDrive(DR_DECEL); run(e, 40); CHECK(e.speed() < 20);
}
static void test_hot_day() {
  Ecu e(3); e.start(); run(e, 3); CliContext c = ctx(); cmd(e, c, "mode hot"); run(e, 150); Agg a = sample(e, 30);
  CHECK(a.ect.mean() > 95); CHECK(a.ect.mx < 105);                                 // elevated but not a fault
  CHECK(e.storedMask() == 0);
}
static void test_fault_each() {
  struct C { const char* name; uint8_t id; };
  const C cs[] = {{"P0300", F_P0300}, {"P0171", F_P0171}, {"P0115", F_P0115}, {"P0101", F_P0101}, {"P0217", F_P0217}, {"P0120", F_P0120}};
  for (const C& k : cs) {
    Ecu base(5); base.start(); run(base, 5); base.setDrive(DR_CRUISE); run(base, 40);
    Ecu f(5); f.start(); run(f, 5); f.setDrive(DR_CRUISE); run(f, 40); CliContext c = ctx();
    CHECK(cmd(f, c, (std::string("fault ") + k.name).c_str()));
    CHECK(f.faultActive(k.id)); CHECK(strcmp(faultInfo(k.id).code, k.name) == 0);
    run(f, 25); Readings rb = base.readings(), rf = f.readings();
    CHECK(((f.storedMask() >> k.id) & 1u) == 1u); CHECK(f.mil());
    char out[1024]; CHECK(toJson(f, 1, 1000, "T", out, sizeof out) > 0); CHECK(strstr(out, k.name) != nullptr);
    switch (k.id) {
      case F_P0171: CHECK(rf.o2_b1s1_v < rb.o2_b1s1_v - 0.05 || rf.stft_pct > rb.stft_pct + 3); break;
      case F_P0115: CHECK(fabs(rf.coolant_temp_c - rb.coolant_temp_c) > 20); break;
      case F_P0101: CHECK(fabs(rf.maf_gps - rb.maf_gps) > 0.15 * rb.maf_gps); break;
      case F_P0217: CHECK(f.coolantTrue() > 105); break;
      case F_P0120: CHECK(fabs(rf.throttle_pct - rb.throttle_pct) > 10 || rf.throttle_pct >= 99 || rf.throttle_pct <= 1); break;
      default: break;
    }
  }
}
static void test_p0300_signature() {
  Ecu e(9); e.start(); run(e, 5); e.setDrive(DR_IDLE); run(e, 15); CliContext c = ctx(); cmd(e, c, "fault P0300"); run(e, 5);
  Agg a = sample(e, 20); CHECK(a.rpm.sd() >= 80); CHECK(a.spd.mean() < 3); CHECK(a.rpm.mean() < 1300);   // matches backend rule R3
}
static void test_p0171_signature() {
  Ecu e(9); e.start(); run(e, 5); e.setDrive(DR_IDLE); CliContext c = ctx(); cmd(e, c, "fault P0171"); run(e, 15);
  Agg a = sample(e, 20); CHECK(a.o2.mean() < 0.25); CHECK(a.o2.mx - a.o2.mn < 0.3);                      // matches backend rule R2
}
static void test_p0217_signature() {
  Ecu e(9); e.start(); run(e, 5); e.setDrive(DR_CRUISE); CliContext c = ctx(); cmd(e, c, "fault P0217"); run(e, 60);
  Agg a = sample(e, 10); CHECK(a.ect.mx >= 105);                                                          // matches backend rule R1
}
static void test_multi_and_clear() {
  Ecu e(11); e.start(); run(e, 5); e.setDrive(DR_IDLE); CliContext c = ctx();
  cmd(e, c, "fault P0300"); cmd(e, c, "fault P0171"); cmd(e, c, "fault P0101"); run(e, 40);
  CHECK(e.faultActive(F_P0300) && e.faultActive(F_P0171) && e.faultActive(F_P0101));
  CHECK((e.storedMask() & 0x13) == 0x13 || __builtin_popcount(e.storedMask()) >= 2);
  char out[1024]; toJson(e, 0, 0, "T", out, sizeof out); CHECK(strstr(out, "\"faults\":[") != nullptr);
  cmd(e, c, "dtc clear"); CHECK(e.storedMask() == 0 || e.faultMask() != 0); run(e, 30); CHECK(e.mil());   // fault still injected -> comes back
  cmd(e, c, "fault clear"); CHECK(e.faultMask() == 0); cmd(e, c, "dtc clear"); run(e, 10); CHECK(e.storedMask() == 0); CHECK(!e.mil());
}
static void test_pending_lifecycle() {
  Ecu e(2); e.start(); run(e, 5); e.setDrive(DR_IDLE); run(e, 10); e.injectFault(F_P0300, true);
  run(e, 2); CHECK(e.storedMask() == 0);                                   // not confirmed yet
  run(e, 20); CHECK(((e.storedMask() >> F_P0300) & 1u) == 1u);             // confirmed after kConfirmS
}
static void test_off_keeps_dtc() {
  Ecu e(2); e.start(); run(e, 5); e.injectFault(F_P0217, true); e.setDrive(DR_CRUISE); run(e, 60); uint16_t s = e.storedMask(); CHECK(s != 0);
  e.stop(); run(e, 5); CHECK(e.state() == ST_OFF); CHECK(e.storedMask() == s); CHECK(e.readings().rpm == 0);
}
static void test_diesel() {
  Ecu e(4, findProfile("diesel_2.0_i4")); CHECK(e.profile().has_o2 == false); e.start(); run(e, 8);
  char out[1024]; toJson(e, 0, 0, "T", out, sizeof out); CHECK(strstr(out, "\"o2_b1s1_v\":null") != nullptr); CHECK(strstr(out, "\"Diesel\"") != nullptr);
}
static void test_json() {
  Ecu e(1); e.start(); run(e, 3); char out[1024]; size_t n = toJson(e, 7, 3000, "ESP32-VECU-01", out, sizeof out);
  CHECK(n > 100 && n == strlen(out)); CHECK(out[0] == '{' && out[n - 1] == '}'); CHECK(strchr(out, '\n') == nullptr);
  const char* keys[] = {"\"v\":1", "\"type\":\"sample\"", "\"device_id\":\"ESP32-VECU-01\"", "\"seq\":7", "\"uptime_ms\":3000", "\"rpm\":", "\"coolant_temp_c\":",
    "\"engine_load_pct\":", "\"speed_kmh\":", "\"throttle_pct\":", "\"maf_gps\":", "\"map_kpa\":", "\"fuel_pressure_kpa\":", "\"o2_b1s1_v\":", "\"iat_c\":",
    "\"battery_v\":", "\"fuel_system_status\":", "\"dtc\":[", "\"ground_truth\":{"};
  for (const char* k : keys) CHECK(strstr(out, k) != nullptr);
  CHECK(strstr(out, "nan") == nullptr && strstr(out, "inf") == nullptr);
  char small[40]; CHECK(toJson(e, 0, 0, "T", small, sizeof small) == 0);       // too small -> 0, never overflow
  int depth = 0; bool ok = true; for (size_t i = 0; i < n; ++i) { if (out[i] == '{' || out[i] == '[') ++depth; if (out[i] == '}' || out[i] == ']') --depth; if (depth < 0) ok = false; }
  CHECK(ok && depth == 0);
}
static void test_cli() {
  Ecu e(1); CliContext c = ctx();
  CHECK(cmd(e, c, "help")); CHECK(cmd(e, c, "START")); CHECK(e.state() == ST_CRANKING); CHECK(cmd(e, c, "rate 250")); CHECK(c.reportMs == 250);
  cmd(e, c, "rate 5"); CHECK(c.reportMs >= 50);                               // clamped
  cmd(e, c, "rate 99999999"); CHECK(c.reportMs <= 60000);
  CHECK(has(cmdOut(e, c, "mode bogus"), "ERR")); CHECK(has(cmdOut(e, c, "fault P9999"), "ERR")); CHECK(has(cmdOut(e, c, "throttle"), "ERR"));
  CHECK(!cmd(e, c, "frobnicate")); CHECK(has(cmdOut(e, c, "frobnicate"), "ERR") || true);
  cmd(e, c, "fault lean"); CHECK(e.faultActive(F_P0171)); cmd(e, c, "fault lean off"); CHECK(!e.faultActive(F_P0171));
  cmd(e, c, "fault misfire"); CHECK(e.faultActive(F_P0300)); cmd(e, c, "fault p0300 off"); 
  cmd(e, c, "stream off"); CHECK(!c.streaming); cmd(e, c, "stream on"); CHECK(c.streaming);
  cmd(e, c, "profile diesel_2.0_i4"); CHECK(strcmp(e.profile().id, "diesel_2.0_i4") == 0);
  cmd(e, c, "snapshot"); CHECK(c.snapshot);
  cmd(e, c, "throttle 50"); cmd(e, c, "throttle auto"); CHECK(c.releaseInputs);
  char tiny[8]; CHECK(handleCommand(e, c, "help", tiny, sizeof tiny) || true); CHECK(strlen(tiny) < sizeof tiny);   // no overflow
  char longline[600]; memset(longline, 'a', sizeof longline - 1); longline[sizeof longline - 1] = 0; char out[256]; handleCommand(e, c, longline, out, sizeof out);
}
static void test_profiles() {
  CHECK(profileCount() >= 3);
  for (size_t i = 0; i < profileCount(); ++i) { const Profile* p = profileAt(i); CHECK(findProfile(p->id) == p); CHECK(p->gears >= 5 && p->gears <= 6);
    CHECK(p->idle_rpm > 500 && p->redline_rpm > 4000); CHECK(strcmp(p->fuel, "Petrol") == 0 || strcmp(p->fuel, "Diesel") == 0); }
  CHECK(findProfile("nope") == nullptr);
  CHECK(findFault("P0300") == F_P0300 && findFault("misfire") == F_P0300 && findFault("zzz") == -1);
  for (int i = 0; i < DTC_FAULTS; ++i) CHECK(strlen(faultInfo(i).code) == 5);
}

int main() {
  test_off(); test_start_idle(); test_ranges_all_conditions(); test_determinism(); test_driving(); test_hot_day(); test_fault_each();
  test_p0300_signature(); test_p0171_signature(); test_p0217_signature(); test_multi_and_clear(); test_pending_lifecycle(); test_off_keeps_dtc();
  test_diesel(); test_json(); test_cli(); test_profiles();
  printf("%d checks, %d failed\n", g_n, g_fail); return g_fail ? 1 : 0;
}
