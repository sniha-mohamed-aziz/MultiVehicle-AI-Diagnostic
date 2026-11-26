#include "ecu_model.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace vecu {

// ---------------------------------------------------------------------------------------------------------------- tables

static const FaultInfo kFaults[F_COUNT] = {
    {"P0300", "misfire", "Random/multiple cylinder misfire detected"},
    {"P0171", "lean", "System too lean (bank 1)"},
    {"P0115", "ect", "Engine coolant temperature sensor circuit malfunction"},
    {"P0101", "maf", "Mass air flow circuit range/performance"},
    {"P0217", "overtemp", "Engine coolant over-temperature condition"},
    {"P0120", "tps", "Throttle position sensor circuit malfunction"},
    {"NOISE", "noise", "Abnormal readings: intermittent spikes and dropouts on several sensors (no DTC)"},
    {"BATT", "battery", "Abnormal readings: charging system low voltage (no DTC)"},
};
const FaultInfo& faultInfo(uint8_t id) { return kFaults[id < F_COUNT ? id : 0]; }

static bool ieq(const char* a, const char* b) {
  for (; *a && *b; ++a, ++b) {
    char x = *a, y = *b;
    if (x >= 'A' && x <= 'Z') x = (char)(x - 'A' + 'a');
    if (y >= 'A' && y <= 'Z') y = (char)(y - 'A' + 'a');
    if (x != y) return false;
  }
  return *a == 0 && *b == 0;
}

int findFault(const char* t) {
  if (!t) return -1;
  for (uint8_t i = 0; i < F_COUNT; ++i)
    if (ieq(t, kFaults[i].code) || ieq(t, kFaults[i].alias)) return i;
  return -1;
}

// Add a vehicle by appending a row: nothing else in the firmware depends on a particular profile.
static const Profile kProfiles[] = {
    {"petrol_1.6_i4", "Generic petrol 1.6 L inline-4", "Petrol", 1.6f, 4, 800, 6500, 0.90f, 90, 90, 9.0f, 200, 0, 380, 0, 6,
     {120, 65, 42, 30, 22, 17.5f}, true},
    {"petrol_1.0_i3", "Generic petrol 1.0 L inline-3", "Petrol", 1.0f, 3, 850, 6200, 0.88f, 90, 90, 7.5f, 185, 0, 380, 0, 5,
     {125, 68, 44, 31, 23, 0}, true},
    {"diesel_2.0_i4", "Generic diesel 2.0 L inline-4 turbo", "Diesel", 2.0f, 4, 780, 4800, 0.85f, 88, 90, 8.5f, 210, 70, 28000, 62000, 6,
     {105, 58, 38, 27, 20, 16}, false},
};
size_t profileCount() { return sizeof(kProfiles) / sizeof(kProfiles[0]); }
const Profile* profileAt(size_t i) { return i < profileCount() ? &kProfiles[i] : nullptr; }
const Profile* findProfile(const char* id) {
  for (size_t i = 0; i < profileCount(); ++i)
    if (ieq(id, kProfiles[i].id)) return &kProfiles[i];
  return nullptr;
}

// Seconds of sustained fault condition (while the engine runs) before the DTC is stored. Pending in between.
static const float kConfirmS[F_COUNT] = {6, 10, 3, 8, 3, 5, 0, 0};

static float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
static float sq(float x) { return x * x; }

const char* Ecu::stateName(State s) {
  static const char* n[] = {"off", "cranking", "idle", "accel", "cruise", "decel"};
  return n[s];
}
const char* Ecu::driveName(Drive d) {
  static const char* n[] = {"idle", "accel", "cruise", "decel", "auto"};
  return n[d];
}

// ---------------------------------------------------------------------------------------------------------------- core
Ecu::Ecu(uint32_t seed, const Profile* p) { prof_ = p ? p : &kProfiles[0]; reset(seed); }

void Ecu::reset(uint32_t seed) {
  rng_ = seed ? seed : 1;
  state_ = ST_OFF; drive_ = DR_AUTO; autoPhaseDrive_ = DR_IDLE;
  t_ = stateT_ = autoT_ = 0;
  speed_ = rpm_ = 0; ambient_ = 25; coolant_ = ambient_; tpsTrue_ = 4; pedalCmd_ = 0; pedalOverride_ = -1;
  cruiseTarget_ = prof_->cruise_kmh; cruiseI_ = 0; thermalScale_ = 1; lambdaPhase_ = 0; fan_ = 0; battSag_ = 0;
  hot_ = fanOn_ = dfco_ = false; gear_ = 0; faults_ = stored_ = 0; misfireKick_ = 0;
  for (uint8_t i = 0; i < F_COUNT; ++i) confirm_[i] = 0;
}

void Ecu::setProfile(const Profile* p) {
  if (!p) return;
  prof_ = p;
  cruiseTarget_ = p->cruise_kmh;
  speed_ = rpm_ = 0; state_ = ST_OFF; gear_ = 0;
}

float Ecu::rnd() {
  rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5;   // xorshift32: deterministic for a given seed
  return (float)(rng_ & 0xFFFFFF) / 16777216.0f;
}
float Ecu::gauss() { return (rnd() + rnd() + rnd() + rnd() - 2.0f) * 1.7320508f; }

float Ecu::pedal() const { return pedalOverride_ >= 0 ? pedalOverride_ : pedalCmd_; }

void Ecu::start() { if (state_ == ST_OFF) { state_ = ST_CRANKING; stateT_ = 0; } }
void Ecu::stop() { state_ = ST_OFF; stateT_ = 0; fanOn_ = false; }
void Ecu::setDrive(Drive d) { drive_ = d; autoT_ = 0; autoPhaseDrive_ = DR_IDLE; cruiseI_ = 0; }
void Ecu::setPedalOverride(float pct) { pedalOverride_ = pct < 0 ? -1.0f : clampf(pct, 0, 100); }
void Ecu::injectFault(uint8_t id, bool on) {
  if (id >= F_COUNT) return;
  if (on) faults_ |= (uint16_t)(1u << id);
  else { faults_ &= (uint16_t)~(1u << id); confirm_[id] = 0; }
}
void Ecu::clearFaults() { for (uint8_t i = 0; i < F_COUNT; ++i) injectFault(i, false); }
void Ecu::clearDtc() { stored_ = 0; for (uint8_t i = 0; i < F_COUNT; ++i) if (!faultActive(i)) confirm_[i] = 0; }
uint16_t Ecu::pendingMask() const {
  uint16_t m = 0;
  for (uint8_t i = 0; i < DTC_FAULTS; ++i)
    if (confirm_[i] > 0 && !((stored_ >> i) & 1u)) m |= (uint16_t)(1u << i);
  return m;
}

// ---------------------------------------------------------------------------------------------------------------- drive cycle
void Ecu::updateAuto(float dt) {
  if (drive_ != DR_AUTO) return;
  autoT_ += dt;
  switch (autoPhaseDrive_) {
    case DR_IDLE:   if (autoT_ > 8)  { autoPhaseDrive_ = DR_ACCEL;  autoT_ = 0; } break;
    case DR_ACCEL:  if (autoT_ > 11) { autoPhaseDrive_ = DR_CRUISE; autoT_ = 0; cruiseI_ = 20; } break;
    case DR_CRUISE: if (autoT_ > 16) { autoPhaseDrive_ = DR_DECEL;  autoT_ = 0; } break;
    case DR_DECEL:  if (speed_ < 2)  { autoPhaseDrive_ = DR_IDLE;   autoT_ = 0; } break;
    default: autoPhaseDrive_ = DR_IDLE; break;
  }
}

void Ecu::updateDrivetrain(float dt) {
  const Profile& p = *prof_;
  Drive eff = drive_ == DR_AUTO ? autoPhaseDrive_ : drive_;
  float target = 0, brake = 0;
  switch (eff) {
    case DR_IDLE:   target = 0; brake = speed_ > 0 ? 3.0f : 0; break;
    case DR_ACCEL:  target = 75; break;
    case DR_CRUISE: {
      float err = cruiseTarget_ - speed_;
      float raw = 1.6f * err + cruiseI_;
      if (raw > 0 && raw < 85) cruiseI_ = clampf(cruiseI_ + 0.6f * err * dt, 0, 60);
      target = clampf(raw, 0, 85);
      if (err < -8) brake = 1.0f;
      break;
    }
    case DR_DECEL:  target = 0; brake = 2.2f; break;
    default: break;
  }
  // pedal moves like a foot: ramp, not a step
  float maxStep = 60.0f * dt;
  pedalCmd_ += clampf(target - pedalCmd_, -maxStep, maxStep);
  float ped = pedal();

  // electronic throttle follows the pedal with a small lag; idle air control keeps ~4 % open
  float tpsTarget = 4.0f + 0.92f * ped;
  tpsTrue_ += (tpsTarget - tpsTrue_) * (1.0f - expf(-dt * 12.0f));

  // gear: highest gear that still keeps the engine above a minimum speed
  float minRpm = ped > 50 ? 2400.0f : 1500.0f;
  int g = 0;
  for (int i = 0; i < p.gears; ++i) if (speed_ * p.k_rpm_per_kmh[i] >= minRpm) g = i;
  gear_ = g;

  // longitudinal dynamics (km/h per second)
  float rpmNorm = clampf(1.0f - sq((rpm_ - 3500.0f) / 4000.0f), 0.3f, 1.0f);
  float tq = 0.55f + 0.45f * rpmNorm;
  float gearBoost = 0.65f + 0.35f * (p.k_rpm_per_kmh[gear_] / p.k_rpm_per_kmh[0]);
  float thr = ped / 100.0f;
  float acc = p.accel_kmh_s * thr * tq * (1.0f - sq(speed_ / p.vmax_kmh)) * gearBoost;
  float drag = speed_ > 0.05f ? 0.25f + 0.0006f * speed_ + 0.00009f * sq(speed_) + (thr < 0.02f ? 0.4f * rpm_ / 3000.0f : 0) : 0;
  speed_ = clampf(speed_ + (acc - drag - brake) * dt, 0, p.vmax_kmh);

  // engine speed: wheel-driven when moving, idle controller / launch slip otherwise
  float idle = p.idle_rpm + clampf((70.0f - coolant_) / 70.0f, 0, 1) * 450.0f;   // fast idle when cold
  float wheel = speed_ * p.k_rpm_per_kmh[gear_];
  float launch = speed_ < 25 ? idle + ped * 18.0f : 0;
  float rpmTarget = fmaxf(idle, fmaxf(wheel, launch));
  if (faultActive(F_P0171) && speed_ < 3) rpmTarget += 70.0f * sinf(t_ * 2.3f);  // vacuum leak: idle hunting
  rpmTarget = fminf(rpmTarget, p.redline_rpm);
  rpm_ += (rpmTarget - rpm_) * (1.0f - expf(-dt * 8.0f));

  dfco_ = ped < 2.0f && rpm_ > 1250 && coolant_ > 60 && speed_ > 5;   // decel fuel cut-off

  // derive the reported state from what is actually happening
  if (ped > 55 && acc > drag + brake + 0.3f) state_ = ST_ACCEL;
  else if (speed_ < 2 && ped < 8) state_ = ST_IDLE;
  else if (ped < 3 && speed_ > 2) state_ = ST_DECEL;
  else state_ = ST_CRUISE;
}

void Ecu::updateThermal(float dt) {
  const float C = 25.0f, Hmax = 307.0f, Kpass = 0.05f, Krad = 0.9f, Ts = prof_->thermostat_c;
  float amb = hot_ ? fmaxf(ambient_, 42.0f) : ambient_;
  bool running = state_ >= ST_IDLE;
  float loadFrac = clampf((tpsTrue_ - 4.0f) / 96.0f, 0, 1);
  float qin = running ? Hmax * (0.12f + 0.88f * loadFrac) * (0.3f + 0.7f * rpm_ / 6000.0f) * (hot_ ? 1.35f : 1.0f) : 0;   // hot day: A/C on
  if (state_ == ST_CRANKING) qin = 5;
  // fan: ECU default is ON when the ECT sensor is faulty; cooling failure (P0217) also disables it
  bool cooling = !faultActive(F_P0217);
  float fanOn = hot_ ? 103.0f : 98.0f, fanOff = hot_ ? 98.0f : 93.0f;   // heat-soaked engine bay: fan engages later
  if (coolant_ > fanOn && cooling) fanOn_ = true;
  else if (coolant_ < fanOff || !cooling) fanOn_ = false;
  if (faultActive(F_P0115) && cooling && running) fanOn_ = true;
  float air = 0.35f + speed_ / 60.0f;
  if (hot_) air *= 0.45f;
  if (fanOn_) air += 1.1f;
  float open = clampf((coolant_ - (Ts - 4.0f)) / 8.0f, 0, 1);
  float krad = Krad * (cooling ? 1.0f : 0.12f);
  float qout = (coolant_ - amb) * (Kpass + krad * air * open);
  coolant_ += thermalScale_ * (qin - qout) / C * dt;
  coolant_ = clampf(coolant_, amb - 1.0f, 135.0f);   // boil-over / limp-home cap
  fan_ = fanOn_ ? 1.0f : 0.0f;
}

void Ecu::updateDtc(float dt) {
  bool running = state_ >= ST_IDLE;
  for (uint8_t i = 0; i < DTC_FAULTS; ++i) {
    bool cond = faultActive(i) && running;
    if (i == F_P0217) cond = cond && coolant_ > 112.0f;     // the code sets only once the engine is genuinely overheating
    if (cond) {
      confirm_[i] += dt;
      if (confirm_[i] >= kConfirmS[i]) stored_ |= (uint16_t)(1u << i);
    } else if (!faultActive(i) && !((stored_ >> i) & 1u)) {
      confirm_[i] = 0;
    }
  }
}

void Ecu::step(float dt) {
  t_ += dt; stateT_ += dt;
  const Profile& p = *prof_;
  if (state_ == ST_CRANKING) {
    rpm_ += (240.0f - rpm_) * (1.0f - expf(-dt * 10.0f));
    speed_ = 0;
    if (stateT_ > 1.4f) { state_ = ST_IDLE; rpm_ = p.idle_rpm * 1.35f; stateT_ = 0; }
  } else if (state_ == ST_OFF) {
    rpm_ *= expf(-dt * 6.0f);
    pedalCmd_ = 0; tpsTrue_ += (4.0f - tpsTrue_) * (1.0f - expf(-dt * 12.0f));
    if (speed_ > 0) speed_ = fmaxf(0.0f, speed_ - (0.6f + 0.01f * speed_) * dt);
    dfco_ = false;
  } else {
    updateAuto(dt);
    updateDrivetrain(dt);
    if (faultActive(F_P0300)) {
      if (rnd() < 2.2f * dt) { float s = 0.4f + 0.6f * rnd(); misfireKick_ = s; rpm_ -= 150.0f * s; }
    }
  }
  misfireKick_ *= expf(-dt * 6.0f);
  lambdaPhase_ += dt * 6.2831853f * (1.0f + 0.5f * clampf((tpsTrue_ - 4.0f) / 96.0f, 0, 1));
  if (lambdaPhase_ > 6.2831853f * 1000) lambdaPhase_ = 0;
  updateThermal(dt);
  updateDtc(dt);
}

// ---------------------------------------------------------------------------------------------------------------- sensors
Readings Ecu::readings() {
  const Profile& p = *prof_;
  Readings r;
  memset(&r, 0, sizeof(r));
  bool running = state_ >= ST_IDLE;
  bool diesel = !p.has_o2;
  float ped = pedal();
  float amb = hot_ ? fmaxf(ambient_, 42.0f) : ambient_;
  float iatC = amb + 0.12f * (coolant_ - amb) * (1.0f - fminf(1.0f, speed_ / 50.0f));   // heat soak at low speed
  float tK = iatC + 273.15f;
  float tpsEff = dfco_ ? 1.0f : tpsTrue_;
  float loadFrac = clampf((tpsTrue_ - 4.0f) / 96.0f, 0, 1);

  // manifold pressure: key-on/engine-off = barometric; petrol = throttle controlled; diesel = turbo boost
  float map;
  if (state_ == ST_OFF) map = 101.0f;
  else if (state_ == ST_CRANKING) map = 95.0f - 25.0f * clampf(stateT_ / 1.4f, 0, 1);
  else if (diesel) map = 99.0f + p.boost_kpa * powf(loadFrac, 1.5f) * clampf(rpm_ / 2200.0f, 0.2f, 1.0f);
  else map = 26.0f + 75.0f * (1.0f - expf(-tpsEff / 32.0f));
  map -= (!diesel && running) ? 3.0f * clampf((rpm_ - p.idle_rpm) / 3000.0f, 0, 1) * (1.0f - loadFrac) : 0;
  map += misfireKick_ * 5.0f;
  if (faultActive(F_P0171) && running && !diesel) map += 8.0f * (1.0f - loadFrac);   // unmetered air through the leak

  float ve = clampf(p.ve_peak * (0.80f + 0.20f * (1.0f - sq((rpm_ - 3200.0f) / 3600.0f))), 0.5f, p.ve_peak);
  float maf = running ? (map * 1000.0f * (p.displacement_l / 1000.0f) * (rpm_ / 120.0f) * ve / (287.0f * tK)) * 1000.0f : 0;
  if (dfco_) maf *= 0.8f;
  float load;
  if (!running) load = 0;
  else if (diesel) load = clampf(16.0f + 0.78f * ped * clampf(rpm_ / 1800.0f, 0.5f, 1.2f), 0, 100);
  else load = clampf(100.0f * (map * ve) / 101.3f, 0, 100);   // PID 04: air mass vs. standard-density full cylinder
  load += misfireKick_ * 8.0f + (running ? 0.4f * gauss() : 0);

  // ---- lambda / oxygen sensors
  bool closed = running && coolant_ > 70.0f && ped < 85.0f && !dfco_ && !faultActive(F_P0115);
  float o1 = 0.45f + 0.38f * tanhf(2.2f * sinf(lambdaPhase_)) + 0.02f * gauss();
  float o2 = 0.66f + 0.04f * sinf(t_ * 0.3f) + 0.01f * gauss();
  uint8_t fs = 0;
  if (running) {
    if (dfco_) { o1 = 0.05f + 0.01f * gauss(); o2 = 0.18f + 0.02f * gauss(); fs = 4; }
    else if (ped >= 85.0f) { o1 = 0.88f + 0.02f * gauss(); fs = 4; }
    else if (!closed) { o1 = 0.62f + 0.05f * gauss(); fs = faultActive(F_P0115) ? 8 : 1; }
    else fs = 2;
    if (faultActive(F_P0115) && running) o1 = 0.72f + 0.06f * gauss();   // ECU assumes cold engine -> enrichment
  }
  float stft = 1.5f * sinf(lambdaPhase_ * 0.5f) + 0.4f * gauss(), ltft = 1.0f + 0.3f * gauss();
  if (faultActive(F_P0171) && running) { o1 = 0.13f + 0.03f * gauss(); o2 = 0.18f + 0.02f * gauss(); stft = 18.0f + gauss(); ltft = 22.0f + 0.6f * gauss(); }
  if (faultActive(F_P0101) && running) {                       // contaminated MAF reads low -> ECU leans the mixture
    o1 -= 0.22f; if (o1 < 0.05f) o1 = 0.05f; ltft = 17.0f + 0.6f * gauss(); stft = 6.0f + gauss(); }
  if (faultActive(F_P0115) && running) ltft = -12.0f + 0.5f * gauss();
  if (faultActive(F_P0300) && running) {
    o1 = o1 * (1.0f - 0.55f) + 0.08f * 0.55f + misfireKick_ * -0.1f; if (o1 < 0.03f) o1 = 0.03f;
    o2 = 0.40f + 0.06f * gauss(); }
  if (faultActive(F_P0300) && !faultActive(F_P0171) && running) stft += 2.5f * gauss();

  // ---- reported values
  float rpmOut = rpm_ + (faultActive(F_P0300) ? 55.0f : 10.0f) * gauss() - misfireKick_ * 120.0f;
  float mafOut = maf + 0.03f * maf * gauss();
  if (faultActive(F_P0101) && running) { mafOut *= 0.55f; load *= 0.72f; }
  float ectOut = coolant_ + 0.25f * gauss();
  if (faultActive(F_P0115)) ectOut = -40.0f;                    // open circuit: ECU decodes the lowest value
  float tpsOut = running || state_ == ST_OFF ? clampf(tpsTrue_ + 0.3f * gauss(), 0, 100) : tpsTrue_;
  if (faultActive(F_P0120) && running && rnd() < 0.28f) tpsOut = rnd() < 0.5f ? 100.0f : 0.0f;   // intermittent signal
  float fuelP = p.fuel_pressure_kpa + p.fuel_pressure_load_kpa * loadFrac + (diesel ? 0.01f : 0.02f) * (p.fuel_pressure_kpa) * gauss();
  if (!running) fuelP = state_ == ST_CRANKING ? 0.6f * p.fuel_pressure_kpa : 0;
  float battery = 12.55f + 0.03f * gauss();
  if (state_ == ST_CRANKING) battery = 10.3f + 0.25f * gauss();
  else if (running) battery = 14.2f - 0.004f * load - (fanOn_ ? 0.18f : 0) + 0.04f * gauss();
  if (faultActive(F_BATT)) battery -= running ? 2.6f : 0.9f;

  float rpmR = clampf(rpmOut, 0, 12000);
  if (faultActive(F_NOISE) && rnd() < 0.5f) {                   // abnormal readings: spikes + dropouts, always inside API bounds
    int which = (int)(rnd() * 6.0f);
    float spike = rnd() < 0.25f ? 0.0f : 1.0f;                  // 25 % of the events are dropouts (reads 0)
    switch (which) {
      case 0: rpmR = clampf(spike ? rpmR + (rnd() < 0.5f ? 1 : -1) * (1500.0f + 2500.0f * rnd()) : 0, 0, 12000); break;
      case 1: ectOut = spike ? ectOut + (rnd() < 0.5f ? 1 : -1) * (25.0f + 20.0f * rnd()) : 0; break;
      case 2: map = spike ? map + (rnd() < 0.5f ? 1 : -1) * (30.0f + 40.0f * rnd()) : 0; break;
      case 3: mafOut = spike ? mafOut * (2.5f + 2.0f * rnd()) : 0; break;
      case 4: tpsOut = spike ? 100.0f : 0; break;
      default: o1 = spike ? 1.4f : 0; break;
    }
  }

  r.rpm = rpmR;
  r.coolant_temp_c = clampf(ectOut, -50, 200);
  r.engine_load_pct = clampf(load, 0, 100);
  r.speed_kmh = clampf(speed_ + 0.15f * gauss() * (speed_ > 0 ? 1 : 0), 0, 400);
  r.throttle_pct = clampf(tpsOut, 0, 100);
  r.maf_gps = clampf(mafOut, 0, 700);
  r.map_kpa = clampf(map + 0.6f * gauss(), 0, 400);
  r.fuel_pressure_kpa = clampf(fuelP, 0, 300000);
  r.has_o2 = running && !diesel;
  r.o2_b1s1_v = clampf(o1, 0, 1.5f);
  r.o2_b1s2_v = clampf(o2, 0, 1.5f);
  r.iat_c = iatC + 0.3f * gauss();
  r.battery_v = battery;
  r.stft_pct = clampf(stft, -25, 25);
  r.ltft_pct = clampf(ltft, -25, 25);
  r.fuel_system_status = fs;
  if (faultActive(F_P0171) && !running) r.fuel_system_status = 0;
  return r;
}

// ---------------------------------------------------------------------------------------------------------------- JSON
static size_t appendDtcArray(char* out, size_t cap, size_t n, uint16_t mask) {
  n += (size_t)snprintf(out + n, cap - n, "[");
  bool first = true;
  for (uint8_t i = 0; i < DTC_FAULTS; ++i) {
    if (!((mask >> i) & 1u)) continue;
    n += (size_t)snprintf(out + n, cap - n, "%s\"%s\"", first ? "" : ",", kFaults[i].code);
    first = false;
  }
  n += (size_t)snprintf(out + n, cap - n, "]");
  return n;
}

size_t toJson(Ecu& ecu, uint32_t seq, uint32_t uptime_ms, const char* deviceId, char* out, size_t cap) {
  if (cap < 700) return 0;
  Readings r = ecu.readings();
  const Profile& p = ecu.profile();
  size_t n = 0;
  n += (size_t)snprintf(out + n, cap - n,
      "{\"v\":1,\"type\":\"sample\",\"device_id\":\"%s\",\"seq\":%lu,\"uptime_ms\":%lu,\"profile\":\"%s\",\"fuel_type\":\"%s\",\"state\":\"%s\","
      "\"readings\":{\"rpm\":%.0f,\"coolant_temp_c\":%.1f,\"engine_load_pct\":%.1f,\"speed_kmh\":%.1f,\"throttle_pct\":%.1f,\"maf_gps\":%.2f,"
      "\"map_kpa\":%.1f,\"fuel_pressure_kpa\":%.0f,",
      deviceId, (unsigned long)seq, (unsigned long)uptime_ms, p.id, p.fuel, Ecu::stateName(ecu.state()),
      r.rpm, r.coolant_temp_c, r.engine_load_pct, r.speed_kmh, r.throttle_pct, r.maf_gps, r.map_kpa, r.fuel_pressure_kpa);
  if (r.has_o2) n += (size_t)snprintf(out + n, cap - n, "\"o2_b1s1_v\":%.3f,\"o2_b1s2_v\":%.3f},", r.o2_b1s1_v, r.o2_b1s2_v);
  else n += (size_t)snprintf(out + n, cap - n, "\"o2_b1s1_v\":null,\"o2_b1s2_v\":null},");
  n += (size_t)snprintf(out + n, cap - n,
      "\"extra\":{\"iat_c\":%.1f,\"battery_v\":%.2f,\"stft_pct\":%.1f,\"ltft_pct\":%.1f,\"fuel_system_status\":%u},\"dtc\":",
      r.iat_c, r.battery_v, r.stft_pct, r.ltft_pct, (unsigned)r.fuel_system_status);
  n = appendDtcArray(out, cap, n, ecu.storedMask());
  n += (size_t)snprintf(out + n, cap - n, ",\"pending_dtc\":");
  n = appendDtcArray(out, cap, n, ecu.pendingMask());
  n += (size_t)snprintf(out + n, cap - n, ",\"mil\":%s,\"ground_truth\":{\"drive\":\"%s\",\"hot_day\":%s,\"faults\":[",
      ecu.mil() ? "true" : "false", Ecu::driveName(ecu.drive()), ecu.hotDay() ? "true" : "false");
  bool first = true;
  for (uint8_t i = 0; i < F_COUNT; ++i) {
    if (!ecu.faultActive(i)) continue;
    n += (size_t)snprintf(out + n, cap - n, "%s\"%s\"", first ? "" : ",", kFaults[i].code);
    first = false;
  }
  n += (size_t)snprintf(out + n, cap - n, "]}}");
  return n < cap ? n : 0;
}

// ---------------------------------------------------------------------------------------------------------------- CLI
static size_t put(char* out, size_t cap, size_t n, const char* fmt, ...) {
  if (n >= cap) return n;
  va_list ap; va_start(ap, fmt);
  int w = vsnprintf(out + n, cap - n, fmt, ap);
  va_end(ap);
  if (w < 0) return n;
  return (size_t)w >= cap - n ? cap - 1 : n + (size_t)w;
}

static size_t listFaults(const Ecu& e, char* out, size_t cap, size_t n) {
  for (uint8_t i = 0; i < F_COUNT; ++i)
    n = put(out, cap, n, "#  %s %-9s %-3s %s\n", kFaults[i].code, kFaults[i].alias, e.faultActive(i) ? "ON" : "off", kFaults[i].description);
  return n;
}

bool handleCommand(Ecu& ecu, CliContext& ctx, const char* line, char* out, size_t cap) {
  char buf[64]; size_t bl = 0;
  while (*line && bl < sizeof(buf) - 1) buf[bl++] = *line++;
  buf[bl] = 0;
  char* tok[4] = {0, 0, 0, 0}; int nt = 0;
  for (char* c = buf; *c && nt < 4;) {
    while (*c == ' ' || *c == '\t' || *c == '\r' || *c == '\n') *c++ = 0;
    if (!*c) break;
    tok[nt++] = c;
    while (*c && *c != ' ' && *c != '\t' && *c != '\r' && *c != '\n') ++c;
  }
  out[0] = 0; size_t n = 0;
  if (nt == 0) return true;
  const char* c0 = tok[0];
  const char* a1 = nt > 1 ? tok[1] : "";
  if (ieq(c0, "help") || ieq(c0, "?")) {
    n = put(out, cap, n, "# Virtual ECU commands:\n# start | stop | status | snapshot\n# mode idle|accel|cruise|decel|auto|hot|normal   (hot = hot day + cruise)\n");
    n = put(out, cap, n, "# throttle <0-100>|auto   speed <kmh>   ambient <C>   thermal <scale>\n# fault list | fault <P0300|misfire|...> [on|off] | fault clear\n");
    n = put(out, cap, n, "# dtc | dtc clear   profile [id]   rate <100-10000 ms>   stream on|off   seed <n>\n");
  } else if (ieq(c0, "start")) { ecu.start(); n = put(out, cap, n, "# cranking\n");
  } else if (ieq(c0, "stop")) { ecu.stop(); n = put(out, cap, n, "# engine off\n");
  } else if (ieq(c0, "snapshot")) { ctx.snapshot = true;
  } else if (ieq(c0, "status")) {
    n = put(out, cap, n, "# state=%s drive=%s hot=%d speed=%.1f rpm=%.0f coolant=%.1f profile=%s rate=%lums stream=%d\n", Ecu::stateName(ecu.state()),
            Ecu::driveName(ecu.drive()), ecu.hotDay() ? 1 : 0, ecu.speed(), ecu.rpmTrue(), ecu.coolantTrue(), ecu.profile().id, (unsigned long)ctx.reportMs, ctx.streaming ? 1 : 0);
    n = listFaults(ecu, out, cap, n);
    n = put(out, cap, n, "# stored_dtc_mask=0x%02x pending_mask=0x%02x mil=%d\n", ecu.storedMask(), ecu.pendingMask(), ecu.mil() ? 1 : 0);
  } else if (ieq(c0, "mode")) {
    if (ieq(a1, "idle")) { ecu.setHotDay(false); ecu.setDrive(DR_IDLE); }
    else if (ieq(a1, "accel")) { ecu.setHotDay(false); ecu.setDrive(DR_ACCEL); }
    else if (ieq(a1, "cruise")) { ecu.setHotDay(false); ecu.setDrive(DR_CRUISE); }
    else if (ieq(a1, "decel")) { ecu.setHotDay(false); ecu.setDrive(DR_DECEL); }
    else if (ieq(a1, "auto")) { ecu.setHotDay(false); ecu.setDrive(DR_AUTO); }
    else if (ieq(a1, "hot")) { ecu.setHotDay(true); ecu.setDrive(DR_CRUISE); }
    else if (ieq(a1, "normal")) { ecu.setHotDay(false); ecu.setDrive(DR_CRUISE); }
    else return n = put(out, cap, n, "# ERR mode: idle|accel|cruise|decel|auto|hot|normal\n"), true;
    ecu.setPedalOverride(-1); ctx.releaseInputs = true;   // a mode command hands the pedal back to the drive model
    if (ecu.state() == ST_OFF) ecu.start();
    n = put(out, cap, n, "# mode=%s%s\n", Ecu::driveName(ecu.drive()), ecu.hotDay() ? " (hot day)" : "");
  } else if (ieq(c0, "throttle")) {
    if (ieq(a1, "auto")) { ecu.setPedalOverride(-1); ctx.releaseInputs = true; n = put(out, cap, n, "# throttle=auto\n"); }
    else if (nt > 1) { ecu.setPedalOverride((float)atof(a1)); n = put(out, cap, n, "# throttle override=%.0f%%\n", atof(a1) < 0 ? 0.0 : atof(a1)); }
    else n = put(out, cap, n, "# ERR throttle <0-100>|auto\n");
  } else if (ieq(c0, "speed")) {
    if (nt > 1) { ecu.setCruiseTarget(clampf((float)atof(a1), 0, 200)); n = put(out, cap, n, "# cruise target set\n"); }
    else n = put(out, cap, n, "# ERR speed <kmh>\n");
  } else if (ieq(c0, "ambient")) {
    if (nt > 1) { ecu.setAmbient(clampf((float)atof(a1), -30, 55)); n = put(out, cap, n, "# ambient set\n"); }
    else n = put(out, cap, n, "# ERR ambient <C>\n");
  } else if (ieq(c0, "thermal")) {
    if (nt > 1) { ecu.setThermalScale(clampf((float)atof(a1), 0.02f, 5)); n = put(out, cap, n, "# thermal scale set (1 = demo speed, 0.07 = near real time)\n"); }
    else n = put(out, cap, n, "# ERR thermal <0.02-5>\n");
  } else if (ieq(c0, "fault")) {
    if (nt == 1 || ieq(a1, "list")) n = listFaults(ecu, out, cap, n);
    else if (ieq(a1, "clear")) { ecu.clearFaults(); n = put(out, cap, n, "# all injected faults removed (stored DTCs remain until `dtc clear`)\n"); }
    else {
      int id = findFault(a1);
      if (id < 0) n = put(out, cap, n, "# ERR unknown fault '%s' (try `fault list`)\n", a1);
      else {
        bool on = !(nt > 2 && ieq(tok[2], "off"));
        ecu.injectFault((uint8_t)id, on);
        n = put(out, cap, n, "# fault %s %s: %s\n", kFaults[id].code, on ? "INJECTED" : "removed", kFaults[id].description);
      }
    }
  } else if (ieq(c0, "dtc")) {
    if (ieq(a1, "clear")) { ecu.clearDtc(); n = put(out, cap, n, "# stored DTCs cleared (mode 04)\n"); }
    else {
      n = put(out, cap, n, "# stored:");
      for (uint8_t i = 0; i < DTC_FAULTS; ++i) if ((ecu.storedMask() >> i) & 1u) n = put(out, cap, n, " %s", kFaults[i].code);
      n = put(out, cap, n, "\n# pending:");
      for (uint8_t i = 0; i < DTC_FAULTS; ++i) if ((ecu.pendingMask() >> i) & 1u) n = put(out, cap, n, " %s", kFaults[i].code);
      n = put(out, cap, n, "\n");
    }
  } else if (ieq(c0, "profile")) {
    if (nt == 1) { for (size_t i = 0; i < profileCount(); ++i) n = put(out, cap, n, "#  %s%s - %s\n", profileAt(i)->id, profileAt(i) == &ecu.profile() ? " *" : "", profileAt(i)->label); }
    else if (const Profile* p = findProfile(a1)) { ecu.setProfile(p); n = put(out, cap, n, "# profile=%s (engine stopped)\n", p->id); }
    else n = put(out, cap, n, "# ERR unknown profile\n");
  } else if (ieq(c0, "rate")) {
    long v = nt > 1 ? atol(a1) : 0;
    if (v >= 100 && v <= 10000) { ctx.reportMs = (uint32_t)v; n = put(out, cap, n, "# rate=%ld ms\n", v); }
    else n = put(out, cap, n, "# ERR rate 100..10000\n");
  } else if (ieq(c0, "stream")) {
    ctx.streaming = !ieq(a1, "off"); n = put(out, cap, n, "# stream=%s\n", ctx.streaming ? "on" : "off");
  } else if (ieq(c0, "seed")) {
    ecu.reset((uint32_t)atol(a1)); n = put(out, cap, n, "# reset with seed\n");
  } else {
    n = put(out, cap, n, "# ERR unknown command '%s' (type help)\n", c0);
    return false;
  }
  return true;
}

}  // namespace vecu
