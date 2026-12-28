set A;
set R {A}; # salones adecuados
set ROOMS := union {a in A} R[a];
set T {A}; # timesets factibles
set TIMESETS := union {a in A} T[a];

### --- Parametros estudiantiles ---
param W_time {a in A, t in T[a]} default 0; # grado de overlap con preferencias estudiantiles modeladas   
param W_col {A, A} default 0; # colition weights between activities
set COL_PAIRS := {a in A, b in A : a < b and W_col[a,b] > 0}; # pares donde el grado de tope es mayor a 0


### --- Parametros de tiempo ---
param TimeWindow default 3; # ventana de tiempo disponible para trasladarse de un salón a otro

param nrDays; param nrWeeks; param slots;
set DAYS {TIMESETS} within 1..nrDays;
set WEEKS {TIMESETS} within 1..nrWeeks;
param START {TIMESETS};
param LEN {TIMESETS};
param END {t in TIMESETS} := START[t] + LEN[t];
param firstDay {t in TIMESETS} := min {i in DAYS[t]} i;
param firstWeek {t in TIMESETS} := min {i in WEEKS[t]} i;
param lastDay  {t in TIMESETS} := max {i in DAYS[t]}  i;
param lastWeek {t in TIMESETS} := max {i in WEEKS[t]} i;

param cap {ROOMS};
param TIME {ROOMS cross ROOMS} default 0; # matriz de tiempo de traslado entre salones

param SharesDay   {t in TIMESETS, u in TIMESETS} := if card(DAYS[t]  inter DAYS[u])  > 0 then 1 else 0;
param SharesWeek  {t in TIMESETS, u in TIMESETS} := if card(WEEKS[t] inter WEEKS[u]) > 0 then 1 else 0;
param OverlapDay  {t in TIMESETS, u in TIMESETS} := if START[t] < END[u] and START[u] < END[t] then 1 else 0;
param FullOverlap {t in TIMESETS, u in TIMESETS} := if SharesDay[t,u]=1 and SharesWeek[t,u]=1 and OverlapDay[t,u]=1 then 1 else 0;

set OverlapTimesets := {t in TIMESETS, u in TIMESETS : FullOverlap[t,u] = 1};

### --- precedencias de actividades ---
# set AFTER;                           # cjto de restricciones de precedencia
# param target {AFTER};                # actividad marcada como la que debe ir despues de las prerequisito
# set Prereq {AFTER} within ALL_ACT;   # actividades que deben ir un tiempo antes de target

# variables scheduling
var xR {a in A, r in R[a]} binary;
var xT {a in A, t in T[a]} binary;
# variable de conteo de colisiones
var zc {COL_PAIRS} >= 0;

### --- OUTPUTS ---
param SCHEDULE_FILEPATH symbolic;

#### parametros para MOP
param Mi default 0 ;
param Mf default 0 ;

param cantobj := 2 ; # cantidad de objetivos del problema
param cantejc := 11 ; # cantidad de ejecuciones para la frontera de pareto
set objetivos := {1..cantobj} ; # conjunto de objetivos del problema
set ejecuciones := {1..cantejc} ; # conjunto de ejecuciones para la frontera de pareto
param g default 0 ; # identifica un objetivo en particular
param sigma{ejecuciones,objetivos} ; # ponderadores para la frontera de pareto
param betha{objetivos} default 0 ; # ponderadores de cada objetivo
param MV{objetivos} default 999999999 ; # mejor valor alcanzado por cada objetivo
param PV{objetivos} default 0 ; # peor valor alcanzado por cada objetivo
param M default 99999; #valor grande

var FO{objetivos} >= 0 ; # funciones objetivos del problema

### Funciones objetivo
minimize FO1 : FO[g] ; # para minimizar cada objetivo por separado
minimize FO2 : sum {i in objetivos} betha[i] * (MV[i] - FO[i])/(MV[i] - PV[i]) ; # para minimizar la funciones objetivos normalizadas

subject to
O1 : FO[1] = sum {a in A, t in T[a]} W_time[a,t] * xT[a,t]; # Preferencias horarias
O2 : FO[2] = sum {(a,b) in COL_PAIRS} W_col[a,b] * zc[a,b];

### --- restricciones ---

# cada actividad en un salón y timeset adecuado
R1 {a in A} : sum{r in R[a]} xR[a,r] = 1;
R2 {a in A} : sum {t in T[a]} xT[a,t] = 1;

# dos actividades que hacen overlap no pueden ir al mismo salón
# R4 {
#     a in A, b in A, r in R[a] inter R[b], t in T[a], u in T[b]:
#         a < b and (t,u) in OverlapTimesets
#     } : xR[a,r] + xR[b,r] <= 3 - xT[a,t] - xT[b,u];

# una actividad target no puede ser programada antes que cualquiera de sus prerequisitos
# R5 {
#     const in AFTER, l in Prereq[const], t in T[l], u in T[target[const]] :
#         SharesDay[t,u] = 1 and SharesWeek[t,u] = 1 and END[t] > START[u]
# } : xT[l,t] + xT[target[const],u] <= 1;


# El tiempo de traslado entre dos actividades que comparten estudiantes debe estar dentro de la ventana de tiempo 
## b después de a
# R6a {
#     (a,b) in COL_PAIRS, t in T[a], u in T[b], r in R[a], s in R[b] :
#         SharesDay[t,u] = 1 and SharesWeek[t,u] = 1
#         and START[u] - END[t] >= 0 and START[u] - END[t] <= TimeWindow
#         and START[u] - END[t] < TIME[r,s]
#     } : xT[a,t] + xT[b,u] + xR[a,r] + xR[b,s] <= 3;

## a después de b (simétrico)
# R6b {
#     (a,b) in COL_PAIRS, t in T[a], u in T[b], r in R[a], s in R[b] :
#         SharesDay[t,u] = 1 and SharesWeek[t,u] = 1
#         and START[t] - END[u] >= 0 and START[t] - END[u] <= TimeWindow
#         and START[t] - END[u] < TIME[s,r]
#     } : xT[a,t] + xT[b,u] + xR[a,r] + xR[b,s] <= 3;

# enlace con score de colisiones
R7 {(a,b) in COL_PAIRS, t in T[a], u in T[b] : (t,u) in OverlapTimesets} :
    zc[a,b] >= xT[a,t] + xT[b,u] - 1;