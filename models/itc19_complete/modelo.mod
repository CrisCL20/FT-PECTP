set S; # estudiantes
set C; # cursos
set Cs {S} within C; # cursos que inscribe el estudiante S
set K {C}; # configuraciones del curso c
set P {c in C, k in K[c]}; # partes de la configuracion
set A {c in C, k in K[c], p in P[c,k]}; # Actividades de la parte P en la configuración para el curso C

set STUDENT_ACT := setof {s in S, c in Cs[s], k in K[c], p in P[c,k], a in A[c,k,p]} (s,a);
set SA {s in S} := setof {c in Cs[s], k in K[c], p in P[c,k], a in A[c,k,p]} a;
set ST_PAIRS := setof {s in S, a in SA[s], b in SA[s]: a < b} (a,b);
set AF := union {c in C, k in K[c], p in P[c,k]} A[c,k,p]; # conjunto de todas las actividades
set R {AF}; # salones adecuados para una actividad
set ROOMS := union {a in AF} R[a];
set PARENT within AF cross AF; # pares de clases que tienen relación padre-hijo, de la forma (hijo, padre)

### --- Parámetros de salones ---

param FICT default 0; # id de salón ficticio 
set A_P := {a in AF: card({r in R[a]: r <> FICT}) > 0};

param limit {AF}; # limite de estudiantes para una clase
param cap {ROOMS}; # capacidad de cada salón
param TRAVEL {ROOMS,ROOMS} default 0; # tiempo de viaje entre salones
param P_Rooms {A_P,ROOMS} default 0; # penalty asociado a asignar la actividad presencial al salón r   

### --- Parámetros de tiempo ---

set T {AF}; # timesets factibles para cada actividad
set UNAVAILABLE {ROOMS}; # timesets donde el salon r no está disponible
set A_T := (union {a in AF} T[a]); # todos los timesets posibles
set R_T := (union {r in ROOMS} UNAVAILABLE[r]);
set TIMESETS := A_T union R_T;
param P_TimeSet {AF, A_T} default 0; # penalty de asignar un timeset a una actividad

param nrDays; param nrWeeks; param slots;
set DAYS {TIMESETS} within 1..nrDays;
set WEEKS {TIMESETS} within 1..nrWeeks;
param START {TIMESETS};
param LEN {TIMESETS};
param END {t in TIMESETS} := START[t] + LEN[t];
param firstDay {t in TIMESETS} := min {i in DAYS[t]} i;
param lastDay  {t in TIMESETS} := max {i in DAYS[t]}  i;
param firstWeek {t in TIMESETS} := min {i in WEEKS[t]} i;
param lastWeek {t in TIMESETS} := max {i in WEEKS[t]} i;

## definicion de overlap
param SharesDay   {t in TIMESETS, u in TIMESETS} := if card(DAYS[t]  inter DAYS[u])  > 0 then 1 else 0;
param SharesWeek  {t in TIMESETS, u in TIMESETS} := if card(WEEKS[t] inter WEEKS[u]) > 0 then 1 else 0;
param OverlapDay  {t in TIMESETS, u in TIMESETS} := if START[t] < END[u] and START[u] < END[t] then 1 else 0;
param OVERLAP {t in TIMESETS, u in TIMESETS} := if SharesDay[t,u]=1 and SharesWeek[t,u]=1 and OverlapDay[t,u]=1 then 1 else 0;

### --- Pesos de optimización
param Wt; param Wr; param Wd; param Ws;
param M default card(S) * card(AF); # constante muy grande

### --- Archivos de salida (los escribe el parser en el .dat; los usa modelo.run)
param SUMMARY_FILEPATH symbolic;    # resumen de la corrida: estado, tiempos, gap y valor de cada criterio
param SOLUTION_FILEPATH symbolic;   # timeset y salón asignados a cada actividad
param ENROLLMENT_FILEPATH symbolic; # seccionamiento: actividades de cada estudiante
param CONFLICT_FILEPATH symbolic;   # conflictos de estudiantes: (estudiante, par de actividades)
param DIST_FILEPATH symbolic;       # penalización de cada distribución blanda violada

### --- distribuciones

set DISTRIBUTIONS;
set HARD within DISTRIBUTIONS; # distribuciones duras
set SOFT within DISTRIBUTIONS; # distribuciones blandas
param is_hard {d in DISTRIBUTIONS} := if d in HARD then 1 else 0;
param P_Dist {SOFT} default 0; # penalty de cada distribución blanda
set AD {DISTRIBUTIONS} ordered within AF; # conjunto de actividades de una distribucion

### --- sub tipos
set SameStart      within DISTRIBUTIONS default {};
set SameTime       within DISTRIBUTIONS default {};
set DifferentTime  within DISTRIBUTIONS default {};
set SameDays       within DISTRIBUTIONS default {};
set DifferentDays  within DISTRIBUTIONS default {};
set SameWeeks      within DISTRIBUTIONS default {};
set DifferentWeeks within DISTRIBUTIONS default {};
set Overlap        within DISTRIBUTIONS default {};
set NotOverlap     within DISTRIBUTIONS default {};
set SameRoom       within DISTRIBUTIONS default {};
set DifferentRoom  within DISTRIBUTIONS default {};
set SameAttendees  within DISTRIBUTIONS default {};
set Precedence     within DISTRIBUTIONS default {};

set WorkDay    within DISTRIBUTIONS default {};  param WorkDay_S    {WorkDay}    integer >= 0;
set MinGap     within DISTRIBUTIONS default {};  param MinGap_G     {MinGap}     integer >= 0;
set MaxDays    within DISTRIBUTIONS default {};  param MaxDays_D    {MaxDays}    integer >= 0;
set MaxDayLoad within DISTRIBUTIONS default {};  param MaxDayLoad_S {MaxDayLoad} integer >= 0;
set MaxBreaks  within DISTRIBUTIONS default {};  param MaxBreaks_R  {MaxBreaks}  integer >= 0;
                                                 param MaxBreaks_S  {MaxBreaks}  integer >= 0;
set MaxBlock   within DISTRIBUTIONS default {};  param MaxBlock_M   {MaxBlock}   integer >= 0;
                                                 param MaxBlock_S   {MaxBlock}   integer >= 0;

set DW_BRK {d in MaxBreaks} := {i in 1..nrDays, w in 1..nrWeeks:
    exists {a in AD[d], t in T[a]} (i in DAYS[t] and w in WEEKS[t])};

set DW_BLK {d in MaxBlock} := {i in 1..nrDays, w in 1..nrWeeks:
    exists {a in AD[d], t in T[a]} (i in DAYS[t] and w in WEEKS[t])};


set K_BRK {d in MaxBreaks, (i,w) in DW_BRK[d]} :=
    setof {a in AD[d], t in T[a], k in START[t] .. END[t] + MaxBreaks_S[d] - 1:
           i in DAYS[t] and w in WEEKS[t]} k;

set K_BLK {d in MaxBlock, (i,w) in DW_BLK[d]} :=
    setof {a in AD[d], t in T[a], k in START[t] .. END[t] + MaxBlock_S[d] - 1:
           i in DAYS[t] and w in WEEKS[t]} k;

# variables scheduling
var xR {a in AF, r in R[a]} binary;
var xT {a in AF, t in T[a]} binary;

# variables seccionamiento
var xCONF {s in S, c in Cs[s], k in K[c]} binary;
var xSEC {STUDENT_ACT} binary;

# 1 si a y b quedan en conflicto: se traslapan o no alcanza el tiempo de viaje
var yc {(a,b) in ST_PAIRS} binary;
# 1 si el estudiante s toma a y b y quedan en conflicto
var cs {s in S, a in SA[s], b in SA[s]: a < b} binary;

# variable para acumular penalización de distribución
var vp {d in SOFT, a in AD[d], b in AD[d]: ord(a, AD[d]) < ord(b, AD[d])} binary;
var zd {d in SOFT} >= 0;

var yDay {d in MaxDays, i in 1..nrDays} binary;
var ext {d in MaxBreaks, (i,w) in DW_BRK[d], k in K_BRK[d,i,w]} binary;
var st  {d in MaxBreaks, (i,w) in DW_BRK[d], k in K_BRK[d,i,w]} >= 0;
var ext_blk {d in MaxBlock, (i,w) in DW_BLK[d], k in K_BLK[d,i,w]} binary;

# variables de las distribuciones blandas grupales
var ovLoad {d in MaxDayLoad inter SOFT, i in 1..nrDays, w in 1..nrWeeks} >= 0; # slots de exceso sobre S
var ovBrk  {d in MaxBreaks inter SOFT, (i,w) in DW_BRK[d]} >= 0;               # quiebres de exceso sobre R
var st_blk {d in MaxBlock inter SOFT, (i,w) in DW_BLK[d], k in K_BLK[d,i,w]} >= 0;          # inicio de bloque en k
var vBlk   {d in MaxBlock inter SOFT, (i,w) in DW_BLK[d], k in K_BLK[d,i,w]} binary;  # bloque largo empieza en k
# floor(P * exceso / nrWeeks): penalización con división entera al final
var pen_int {d in (MaxDayLoad union MaxBreaks union MaxBlock) inter SOFT} integer >= 0;


# minimizar penalizaciones * pesos
minimize FO: 
    Wt * sum{a in AF, t in T[a]} P_TimeSet[a,t] * xT[a,t] +
    Wr * sum{a in A_P, r in R[a]} P_Rooms[a,r] * xR[a,r] +
    Wd * sum{d in SOFT} P_Dist[d] * zd[d] +
    Ws * sum {s in S, a in SA[s], b in SA[s]: a < b} cs[s,a,b]
;

subject to

### --- Restricciones seccionamiento

# Estudiante va a una solo configuracion y solo de cursos que preinscribe
R1 {s in S, c in Cs[s]} : sum {k in K[c]} xCONF[s,c,k] = 1;

# Se va a lo más a una clase de la subparte elegida
R2 {s in S, c in Cs[s], k in K[c], p in P[c,k]} : sum{a in A[c,k,p]} xSEC[s,a] = xCONF[s,c,k];

# Respetar maximo de estudiantes de una clase
R3 {a in AF} : sum{s in S: (s,a) in STUDENT_ACT} xSEC[s,a] <= limit[a];

# Si se va a una clase hija, se debe ir a la padre también
R4 {s in S, (a_ch, a_par) in PARENT: (s, a_ch) in STUDENT_ACT} : xSEC[s,a_ch] <= xSEC[s,a_par];

### --- Restricciones scheduling
# cada actividad en un salón y timeset adecuado
R5 {a in AF} : sum{r in R[a]} xR[a,r] = 1;
R6 {a in AF} : sum {t in T[a]} xT[a,t] = 1;

# dos actividades que hacen overlap no pueden ir al mismo salón
R7 {
    a in AF, b in AF, r in R[a] inter R[b], t in T[a], u in T[b]:
        a < b and OVERLAP[t,u] == 1 and r <> FICT
    } : xR[a,r] + xR[b,r] <= 3 - xT[a,t] - xT[b,u];

# una actividad no se puede asignar a un salon si esta está asignada a un timeset que hace overlap
# con algún timeset en los que el salón no está disponible
R8 {
    a in AF, r in R[a], t in T[a]:
        exists {u in UNAVAILABLE[r]} OVERLAP[t,u] == 1
} : xT[a,t] + xR[a,r] <= 1 ;

# respetar capacidad de los salones
R9 {
    a in AF, r in R[a]
} : sum {s in S: (s,a) in STUDENT_ACT} xSEC[s,a] <= cap[r]  + M * (1 - xR[a,r]);

### --- Restricciones de distribución duras

D_SameStart {
    d in SameStart inter HARD, a in AD[d], b in AD[d],
    start in setof {t in T[a] union T[b]} START[t]:
        a < b
} : sum {t in T[a]: START[t] = start} xT[a,t] = sum {u in T[b]: START[u] = start} xT[b,u];

D_SameTime {
    d in SameTime inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]:
                       (START[t] <= START[u] and END[u] <= END[t])
                    or (START[u] <= START[t] and END[t] <= END[u])} xT[b,u];

D_DifferentTime {
    d in DifferentTime inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]: OverlapDay[t,u] = 0} xT[b,u];

D_SameDays {
    d in SameDays inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]:
                       card(DAYS[u] diff DAYS[t]) = 0
                    or card(DAYS[t] diff DAYS[u]) = 0} xT[b,u];

D_DifferentDays {
    d in DifferentDays inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]: SharesDay[t,u] = 0} xT[b,u];

D_SameWeeks {
    d in SameWeeks inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]:
                       card(WEEKS[u] diff WEEKS[t]) = 0      # semanas de u ⊆ semanas de t
                    or card(WEEKS[t] diff WEEKS[u]) = 0} xT[b,u];  # semanas de t ⊆ semanas de u

D_DifferentWeeks {
    d in DifferentWeeks inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]: SharesWeek[t,u] = 0} xT[b,u];

D_Overlap {
    d in Overlap inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
}: xT[a,t] <= sum {u in T[b] : OVERLAP[t,u] = 1} xT[b,u];

D_NotOverlap {
    d in NotOverlap inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
}: xT[a,t] <= sum {u in T[b]: OVERLAP[t,u] = 0 } xT[b,u];

D_SameRoom {
    d in SameRoom inter HARD, a in AD[d], b in AD[d], r in R[a] union R[b]:
        a < b
} : (if r in R[a] then xR[a,r] else 0) = (if r in R[b] then xR[b,r] else 0);

D_DiffrentRoon {
    d in DifferentRoom inter HARD, a in AD[d], b in AD[d], r in R[a] inter R[b]:
        a < b and r <> FICT
}: xR[a,r] + xR[b,r] <= 1;

D_SameAttendees {
    d in SameAttendees inter HARD, a in AD[d], b in AD[d], t in T[a], u in T[b], r in R[a], v in R[b]:
        a < b 
        and END[t] + TRAVEL[r,v] > START[u]
        and END[u] + TRAVEL[v,r] > START[t]
        and (SharesDay[t,u] = 1 and SharesWeek[t,u] = 1)
} : xR[a,r] + xT[a,t] <= 3 - xR[b,v] - xT[b,u] ;

D_Precedence {
    d in Precedence inter HARD, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : xT[a,t] <= sum {u in T[b]:
                       firstWeek[t] < firstWeek[u]
                    or (firstWeek[t] = firstWeek[u]
                        and (firstDay[t] < firstDay[u]
                             or (firstDay[t] = firstDay[u] and END[t] <= START[u])))} xT[b,u];

D_WorkDay {
    d in WorkDay inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]:
                       SharesDay[t,u] = 0
                    or SharesWeek[t,u] = 0
                    or max(END[t], END[u]) - min(START[t], START[u]) <= WorkDay_S[d]} xT[b,u];

D_MinGap {
    d in MinGap inter HARD, a in AD[d], b in AD[d], t in T[a]:
        a < b
} : xT[a,t] <= sum {u in T[b]:
                       SharesDay[t,u] = 0
                    or SharesWeek[t,u] = 0
                    or END[t] + MinGap_G[d] <= START[u]
                    or END[u] + MinGap_G[d] <= START[t]} xT[b,u];

D_MaxDays_use {
    d in MaxDays, a in AD[d], i in 1..nrDays
} : yDay[d,i] >= sum {t in T[a]: i in DAYS[t]} xT[a,t];

D_MaxDays {
    d in MaxDays inter HARD
} : sum {i in 1..nrDays} yDay[d,i] <= MaxDays_D[d];

D_MaxDayLoad {
    d in MaxDayLoad inter HARD, i in 1..nrDays, w in 1..nrWeeks:
    sum {a in AD[d]} max {t in T[a]} (if i in DAYS[t] and w in WEEKS[t] then LEN[t] else 0)
        > MaxDayLoad_S[d]
} : sum {a in AD[d], t in T[a]: i in DAYS[t] and w in WEEKS[t]} LEN[t] * xT[a,t]
    <= MaxDayLoad_S[d];

D_MaxBreaks_lo {
    d in MaxBreaks, (i,w) in DW_BRK[d], k in K_BRK[d,i,w], a in AD[d]:
        exists {t in T[a]} (i in DAYS[t] and w in WEEKS[t]
                            and START[t] <= k and k < END[t] + MaxBreaks_S[d])
} : ext[d,i,w,k] >= sum {t in T[a]: i in DAYS[t] and w in WEEKS[t]
                                     and START[t] <= k and k < END[t] + MaxBreaks_S[d]} xT[a,t];

D_MaxBreaks_up {
    d in MaxBreaks, (i,w) in DW_BRK[d], k in K_BRK[d,i,w]
} : ext[d,i,w,k] <= sum {a in AD[d], t in T[a]: i in DAYS[t] and w in WEEKS[t]
                                     and START[t] <= k and k < END[t] + MaxBreaks_S[d]} xT[a,t];

D_MaxBreaks_st1 {
    d in MaxBreaks, (i,w) in DW_BRK[d], k in K_BRK[d,i,w]: k-1 in K_BRK[d,i,w]
} : st[d,i,w,k] >= ext[d,i,w,k] - ext[d,i,w,k-1];

D_MaxBreaks_st0 {
    d in MaxBreaks, (i,w) in DW_BRK[d], k in K_BRK[d,i,w]: k-1 not in K_BRK[d,i,w]
} : st[d,i,w,k] >= ext[d,i,w,k];

D_MaxBreaks {
    d in MaxBreaks inter HARD, (i,w) in DW_BRK[d]
} : sum {k in K_BRK[d,i,w]} st[d,i,w,k] <= MaxBreaks_R[d] + 1;

D_MaxBlock_lo {
    d in MaxBlock, (i,w) in DW_BLK[d], k in K_BLK[d,i,w], a in AD[d]:
        exists {t in T[a]} (i in DAYS[t] and w in WEEKS[t]
                            and START[t] <= k and k < END[t] + MaxBlock_S[d])
} : ext_blk[d,i,w,k] >= sum {t in T[a]: i in DAYS[t] and w in WEEKS[t]
                                         and START[t] <= k and k < END[t] + MaxBlock_S[d]} xT[a,t];

D_MaxBlock_up {
    d in MaxBlock, (i,w) in DW_BLK[d], k in K_BLK[d,i,w]
} : ext_blk[d,i,w,k] <= sum {a in AD[d], t in T[a]: i in DAYS[t] and w in WEEKS[t]
                                         and START[t] <= k and k < END[t] + MaxBlock_S[d]} xT[a,t];

D_MaxBlock {
    d in MaxBlock inter HARD, a in AD[d], b in AD[d], t in T[a], u in T[b], (i,w) in DW_BLK[d]:
        a < b
        and i in DAYS[t] and i in DAYS[u] and w in WEEKS[t] and w in WEEKS[u]
        and max(END[t], END[u]) - min(START[t], START[u]) > MaxBlock_M[d]
        and forall {k in min(START[t], START[u]) .. max(END[t], END[u]) - 1} k in K_BLK[d,i,w]
} : sum {k in min(START[t], START[u]) .. max(END[t], END[u]) - 1} ext_blk[d,i,w,k]
    + xT[a,t] + xT[b,u]
    <= max(END[t], END[u]) - min(START[t], START[u]) + 1;

### --- Penalizaciones

## -- par a par: vp[d,a,b] = 1 si el par viola d. Misma condición de compatibilidad que la dura,
##    como cota inferior: si a toma t y b no toma ningún u compatible, vp >= 1 - 0 = 1

S_SameStart {
    d in SameStart inter SOFT, a in AD[d], b in AD[d],
    start in setof {t in T[a]} START[t]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= sum {t in T[a]: START[t] = start} xT[a,t]
               - sum {u in T[b]: START[u] = start} xT[b,u];

S_SameTime {
    d in SameTime inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]:
                       (START[t] <= START[u] and END[u] <= END[t])
                    or (START[u] <= START[t] and END[t] <= END[u])} xT[b,u];

S_DifferentTime {
    d in DifferentTime inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]: OverlapDay[t,u] = 0} xT[b,u];

S_SameDays {
    d in SameDays inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]:
                       card(DAYS[u] diff DAYS[t]) = 0
                    or card(DAYS[t] diff DAYS[u]) = 0} xT[b,u];

S_DifferentDays {
    d in DifferentDays inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]: SharesDay[t,u] = 0} xT[b,u];

S_SameWeeks {
    d in SameWeeks inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]:
                       card(WEEKS[u] diff WEEKS[t]) = 0
                    or card(WEEKS[t] diff WEEKS[u]) = 0} xT[b,u];

S_DifferentWeeks {
    d in DifferentWeeks inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]: SharesWeek[t,u] = 0} xT[b,u];

S_Overlap {
    d in Overlap inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]: OVERLAP[t,u] = 1} xT[b,u];

S_NotOverlap {
    d in NotOverlap inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]: OVERLAP[t,u] = 0} xT[b,u];

S_SameRoom {
    d in SameRoom inter SOFT, a in AD[d], b in AD[d], r in R[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xR[a,r] - (if r in R[b] then xR[b,r] else 0);

S_DifferentRoom {
    d in DifferentRoom inter SOFT, a in AD[d], b in AD[d], r in R[a] inter R[b]:
        ord(a, AD[d]) < ord(b, AD[d]) and r <> FICT
} : vp[d,a,b] >= xR[a,r] + xR[b,r] - 1;

S_SameAttendees {
    d in SameAttendees inter SOFT, a in AD[d], b in AD[d],
    t in T[a], u in T[b], r in R[a], v in R[b]:
        ord(a, AD[d]) < ord(b, AD[d])
        and END[t] + TRAVEL[r,v] > START[u]
        and END[u] + TRAVEL[v,r] > START[t]
        and SharesDay[t,u] = 1 and SharesWeek[t,u] = 1
} : vp[d,a,b] >= xR[a,r] + xT[a,t] + xR[b,v] + xT[b,u] - 3;

S_Precedence {
    d in Precedence inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]:
                       firstWeek[t] < firstWeek[u]
                    or (firstWeek[t] = firstWeek[u]
                        and (firstDay[t] < firstDay[u]
                             or (firstDay[t] = firstDay[u] and END[t] <= START[u])))} xT[b,u];

S_WorkDay {
    d in WorkDay inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]:
                       SharesDay[t,u] = 0
                    or SharesWeek[t,u] = 0
                    or max(END[t], END[u]) - min(START[t], START[u]) <= WorkDay_S[d]} xT[b,u];

S_MinGap {
    d in MinGap inter SOFT, a in AD[d], b in AD[d], t in T[a]:
        ord(a, AD[d]) < ord(b, AD[d])
} : vp[d,a,b] >= xT[a,t] - sum {u in T[b]:
                       SharesDay[t,u] = 0
                    or SharesWeek[t,u] = 0
                    or END[t] + MinGap_G[d] <= START[u]
                    or END[u] + MinGap_G[d] <= START[t]} xT[b,u];

# penalización ITC de las par a par: número de pares que violan
S_Pairs {
    d in SOFT diff (MaxDays union MaxDayLoad union MaxBreaks union MaxBlock)
} : zd[d] >= sum {a in AD[d], b in AD[d]: ord(a, AD[d]) < ord(b, AD[d])} vp[d,a,b];

## -- MaxDays: penalty x días sobre D (reutiliza yDay y D_MaxDays_use)
S_MaxDays {
    d in MaxDays inter SOFT
} : zd[d] >= sum {i in 1..nrDays} yDay[d,i] - MaxDays_D[d];

## -- MaxDayLoad: exceso de carga sobre S en cada día-semana
S_MaxDayLoad_ov {
    d in MaxDayLoad inter SOFT, i in 1..nrDays, w in 1..nrWeeks
} : ovLoad[d,i,w] >= sum {a in AD[d], t in T[a]: i in DAYS[t] and w in WEEKS[t]} LEN[t] * xT[a,t]
                     - MaxDayLoad_S[d];

## -- MaxBreaks: quiebres sobre R en cada día-semana (reutiliza ext y st)
S_MaxBreaks_ov {
    d in MaxBreaks inter SOFT, (i,w) in DW_BRK[d]
} : ovBrk[d,i,w] >= sum {k in K_BRK[d,i,w]} st[d,i,w,k] - 1 - MaxBreaks_R[d];

## -- MaxBlock: bloques de >= 2 clases que duran más de M (reutiliza ext_blk)
# inicio de bloque: k cubierto y k-1 no
S_MaxBlock_st1 {
    d in MaxBlock inter SOFT, (i,w) in DW_BLK[d], k in K_BLK[d,i,w]: k-1 in K_BLK[d,i,w]
} : st_blk[d,i,w,k] >= ext_blk[d,i,w,k] - ext_blk[d,i,w,k-1];

S_MaxBlock_st0 {
    d in MaxBlock inter SOFT, (i,w) in DW_BLK[d], k in K_BLK[d,i,w]: k-1 not in K_BLK[d,i,w]
} : st_blk[d,i,w,k] >= ext_blk[d,i,w,k];

# el bloque que empieza en k es largo si contiene un par (t,u) que abarca más de M slots
# y la ocupación es continua desde k hasta el término del par (cada bloque cuenta una vez)
S_MaxBlock_long {
    d in MaxBlock inter SOFT, a in AD[d], b in AD[d], t in T[a], u in T[b],
    (i,w) in DW_BLK[d], k in K_BLK[d,i,w]:
        a < b
        and i in DAYS[t] and i in DAYS[u] and w in WEEKS[t] and w in WEEKS[u]
        and max(END[t], END[u]) - min(START[t], START[u]) > MaxBlock_M[d]
        and k <= min(START[t], START[u])
        and forall {j in k .. max(END[t], END[u]) - 1} j in K_BLK[d,i,w]
} : vBlk[d,i,w,k] >= st_blk[d,i,w,k] + xT[a,t] + xT[b,u]
                   + sum {j in k .. max(END[t], END[u]) - 1} ext_blk[d,i,w,j]
                   - (max(END[t], END[u]) - k) - 2;

## -- división entera al final: P * zd = floor(P * exceso / nrWeeks)
#  nrWeeks * pen_int >= P * exceso - (nrWeeks - 1)  =>  pen_int = floor(P * exceso / nrWeeks)
S_MaxDayLoad_div {
    d in MaxDayLoad inter SOFT
} : nrWeeks * pen_int[d] >= P_Dist[d] * sum {i in 1..nrDays, w in 1..nrWeeks} ovLoad[d,i,w]
                            - (nrWeeks - 1);

S_MaxBreaks_div {
    d in MaxBreaks inter SOFT
} : nrWeeks * pen_int[d] >= P_Dist[d] * sum {(i,w) in DW_BRK[d]} ovBrk[d,i,w]
                            - (nrWeeks - 1);

S_MaxBlock_div {
    d in MaxBlock inter SOFT
} : nrWeeks * pen_int[d] >= P_Dist[d] * sum {(i,w) in DW_BLK[d], k in K_BLK[d,i,w]} vBlk[d,i,w,k]
                            - (nrWeeks - 1);

S_Div {
    d in (MaxDayLoad union MaxBreaks union MaxBlock) inter SOFT
} : P_Dist[d] * zd[d] >= pen_int[d];

### --- Conflictos de estudiantes
C_time {(a,b) in ST_PAIRS, t in T[a]: exists {u in T[b]} OVERLAP[t,u] = 1} :
    yc[a,b] >= xT[a,t] + sum {u in T[b]: OVERLAP[t,u] = 1} xT[b,u] - 1;

C_travel {(a,b) in ST_PAIRS, t in T[a], u in T[b], r in R[a], v in R[b]:
        OVERLAP[t,u] = 0 and SharesDay[t,u] = 1 and SharesWeek[t,u] = 1
        and END[t] + TRAVEL[r,v] > START[u] and END[u] + TRAVEL[v,r] > START[t]} :
    yc[a,b] >= xT[a,t] + xT[b,u] + xR[a,r] + xR[b,v] - 3;

C_student {s in S, a in SA[s], b in SA[s]: a < b} :
    cs[s,a,b] >= xSEC[s,a] + xSEC[s,b] + yc[a,b] - 2;