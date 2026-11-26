#pragma once
/*
 * Virtual ECU physical model. Pure C++11 - no Arduino headers - so it is unit-tested on the host (`pio test -e native`).
 *
 * The values are produced by a small simulation (gears, throttle -> manifold pressure -> air mass flow, thermostat and
 * fan thermal model, closed-loop lambda dither, battery/alternator), NOT by random numbers. Fault injection modifies the
 * physics/sensor path of the affected component. It is a SOFTWARE MODEL, not real OBD-II traffic and not a real vehicle.
 */
#include <stddef.h>
#include <stdint.h>

namespace vecu {

enum State : uint8_t { ST_OFF, ST_CRANKING, ST_IDLE, ST_ACCEL, ST_CRUISE, ST_DECEL };
enum Drive : uint8_t { DR_IDLE, DR_ACCEL, DR_CRUISE, DR_DECEL, DR_AUTO };

// Injectable faults. The first six carry a standard generic powertrain DTC; the last two are "abnormal reading" cases.
enum FaultId : uint8_t { F_P0300, F_P0171, F_P0115, F_P0101, F_P0217, F_P0120, F_NOISE, F_BATT, F_COUNT };
static const uint8_t DTC_FAULTS = 6;

struct FaultInfo { const char* code; const char* alias; const char* description; };
const FaultInfo& faultInfo(uint8_t id);
int findFault(const char* token);               // by DTC code ("P0300") or alias ("misfire"); -1 if unknown

// Vehicle profile: extensible table (see profiles.cpp-style table in ecu_model.cpp).
struct Profile {
  const char* id;
  const char* label;
  const char* fuel;            // "Petrol" | "Diesel"
  float displacement_l;
  uint8_t cylinders;
  float idle_rpm, redline_rpm;
  float ve_peak;               // peak volumetric efficiency (0..1)
  float thermostat_c;          // thermostat regulating temperature
  float cruise_kmh;            // default cruise target
  float accel_kmh_s;           // full-throttle acceleration at low speed
  float vmax_kmh;
  float boost_kpa;             // extra manifold pressure at full load (turbo); 0 = naturally aspirated
  float fuel_pressure_kpa;     // petrol: port-injection gauge pressure; diesel: common-rail pressure at idle
  float fuel_pressure_load_kpa;// added at full load (diesel rail)
  uint8_t gears;
  float k_rpm_per_kmh[6];      // rpm = speed * k (per gear)
  bool has_o2;                 // false for diesel: lambda sensors are not reported
};
size_t profileCount();
const Profile* profileAt(size_t i);
const Profile* findProfile(const char* id);

struct Readings {              // keys match backend SensorSample exactly; NAN-free: validity is carried by the has_* flags
  float rpm, coolant_temp_c, engine_load_pct, speed_kmh, throttle_pct, maf_gps, map_kpa, fuel_pressure_kpa, o2_b1s1_v, o2_b1s2_v;
  bool has_o2;
  float iat_c, battery_v, stft_pct, ltft_pct;
  uint8_t fuel_system_status;  // OBD-II PID 03 code: 0 off, 1 open loop (cold), 2 closed loop, 4 open loop (WOT/fuel cut), 8 open loop (system fault)
};

class Ecu {
 public:
  explicit Ecu(uint32_t seed = 1, const Profile* p = nullptr);

  void reset(uint32_t seed);
  void setProfile(const Profile* p);
  const Profile& profile() const { return *prof_; }

  // --- operator controls
  void start();                              // key on + crank (no-op if already running)
  void stop();                               // key off
  void setDrive(Drive d);
  void setPedalOverride(float pct);          // 0..100, or <0 to release manual pedal
  void setAmbient(float c) { ambient_ = c; }
  void setCruiseTarget(float kmh) { cruiseTarget_ = kmh; }
  void setThermalScale(float s) { thermalScale_ = s; }   // 1 = demo speed (warm-up ~40 s); ~0.07 = real-time like
  void injectFault(uint8_t id, bool on);
  void clearFaults();
  void clearDtc();                           // OBD-II mode 04 equivalent (clears stored DTCs, not the injected fault)
  void setHotDay(bool on) { hot_ = on; }

  // --- simulation
  void step(float dt_s);
  Readings readings();                       // draws sensor noise: call once per reported sample

  // --- state
  State state() const { return state_; }
  Drive drive() const { return drive_; }
  bool faultActive(uint8_t id) const { return (faults_ >> id) & 1u; }
  uint16_t faultMask() const { return faults_; }
  uint16_t storedMask() const { return stored_; }
  uint16_t pendingMask() const;
  bool mil() const { return stored_ != 0; }
  bool hotDay() const { return hot_; }
  float speed() const { return speed_; }
  float coolantTrue() const { return coolant_; }
  float rpmTrue() const { return rpm_; }
  float simTime() const { return t_; }
  static const char* stateName(State s);
  static const char* driveName(Drive d);

 private:
  float rnd();                 // uniform [0,1)
  float gauss();               // ~N(0,1)
  float pedal() const;
  void updateAuto(float dt);
  void updateDrivetrain(float dt);
  void updateThermal(float dt);
  void updateDtc(float dt);

  const Profile* prof_;
  uint32_t rng_;
  State state_;
  Drive drive_, autoPhaseDrive_;
  float t_, stateT_, autoT_;
  float speed_, rpm_, coolant_, ambient_, tpsTrue_, pedalCmd_, pedalOverride_, cruiseTarget_;
  float cruiseI_, thermalScale_, lambdaPhase_, fan_, battSag_;
  bool hot_, fanOn_, dfco_;
  int gear_;
  uint16_t faults_, stored_;
  float confirm_[F_COUNT];
  float misfireKick_;
};

// ---- JSON / CLI helpers (also pure, host-tested)
// Writes one JSON line (no trailing newline). Returns length (excluding NUL), or 0 if the buffer is too small.
size_t toJson(Ecu& ecu, uint32_t seq, uint32_t uptime_ms, const char* deviceId, char* out, size_t cap);

// Handles one text command. Writes the human-readable reply (lines prefixed with '#') into `out`.
// Returns true if the command was recognised. `reportMs` is updated by `rate`.
struct CliContext { uint32_t reportMs; bool streaming; uint8_t selectedFault; bool snapshot; bool releaseInputs; };
bool handleCommand(Ecu& ecu, CliContext& ctx, const char* line, char* out, size_t cap);

}  // namespace vecu
