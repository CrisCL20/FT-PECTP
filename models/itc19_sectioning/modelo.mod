set S; # estudiantes
set C; # cursos
set Cs {S} within C; # cursos que inscribe el estudiante S
set CONFIG {C}; # configuraciones del curso c
set PART {c in C, conf in CONFIG[c]}; # partes de la configuracion
set A {c in C, conf in CONFIG[c], p in PART[c,conf]}; # Actividades de la parte P en la configuración para el curso C

set STUDENT_ACT := setof {s in S, c in Cs[s], conf in CONFIG[c], p in PART[c,conf], a in A[c,conf,p]} (s,a);
set ALL_ACT := union {c in C, conf in CONFIG[c], p in PART[c,conf]} A[c,conf,p]; # conjunto de todas las actividades
set R {ALL_ACT}; # salones adecuados para una actividad
set ROOMS := union {a in ALL_ACT} R[a];
set PARENT within ALL_ACT cross ALL_ACT; # pares de clases que tienen relación padre-hijo, de la forma (hijo, padre)

param FICT default 0; # id de salón ficticio 
set A_P := {a in ALL_ACT: card({r in R[a]: r <> FICT}) > 0};

param limit {ALL_ACT}; # limite de estudiantes para una clase
param cap {ROOMS}; # capacidad de cada salón
param cap_min {a in A_P} := min {r in R[a] : r <> FICT} cap[r]; # capacidad del salon más chico para una actividad
param ecap {a in ALL_ACT} := if a in A_P then min(limit[a], cap_min[a]) else limit[a];

param SECTION_FILEPATH symbolic;
param PENDING_FILEPATH symbolic;
param DETAIL_FILEPATH symbolic;

param W := 1 + sum {a in A_P} (limit[a])^2;;

var x {s in S, c in Cs[s], config in CONFIG[c]} binary;
var alpha {STUDENT_ACT} binary;

# las secciones se deben hacer al rededor del salón con menor capacidad
minimize FO1: sum{a in A_P} (((sum{s in S: (s,a) in STUDENT_ACT} alpha[s,a]) - cap_min[a]) ^ 2)
              + W * sum{s in S, c in Cs[s]} (1 - sum{conf in CONFIG[c]} x[s,c,conf]);

subject to

# Estudiante va a una solo configuracion y solo de cursos que preinscribe
R1 {s in S, c in Cs[s]} : sum {conf in CONFIG[c]} x[s,c,conf] <= 1;

# Se va a lo más a una clase de la subparte elegida
R2 {s in S, c in Cs[s], conf in CONFIG[c], p in PART[c,conf]} : sum{a in A[c,conf,p]} alpha[s,a] = x[s,c,conf];

# Respetar maximo de estudiantes de una clase
R3 {a in ALL_ACT} : sum{s in S: (s,a) in STUDENT_ACT} alpha[s,a] <= ecap[a];

# Si se va a una clase hija, se debe ir a la padre también
R4 {s in S, (a_ch, a_par) in PARENT: (s, a_ch) in STUDENT_ACT} : alpha[s,a_ch] <= alpha[s,a_par];