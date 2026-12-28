import os
import re
import xml.etree.ElementTree as ET
import numpy as np
from typing import Literal, Callable
import logging
from pathlib import Path
from glob import glob

import ITCinstanemodel as itc

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("parser")

SEED=42

def write_sigmas(dat_file):
    cantejc = 11
    sigmas = np.zeros(shape=(cantejc, 2),dtype=np.float64)

    sigmas[0,0] = .00001
    sigmas[0,1] = .99999
    
    half_point = cantejc // 2
    
    weights = (1+np.arange(half_point-1)) / (cantejc - 1)
    sigmas[1:half_point,0] = weights
    sigmas[1:half_point,1] = 1 - weights

    sigmas[half_point,:] = [.5,.5]
    
    sigmas[half_point+1:-1,0] = 1 - weights
    sigmas[half_point+1:-1,1] = weights
    
    sigmas[-1,:] = [0.99999,0.00001]

    logger.info("Escribiendo sigmas (parámetro para multiobj)")
    dat_file.write("param sigma\n")
    dat_file.write(": 1   2 :=\n")
    for i, [sigma_a, sigma_b] in enumerate(sigmas):
        dat_file.write(f"{i+1} {sigma_a:.5f} {sigma_b:.5f}\n")
    dat_file.write(";\n")

def write_itc_complete(dat_path, ROOMS, COURSES, DISTRIBUTIONS, STUDENTS,
                       nm_days, nm_weeks, nm_slots, weights, fict_room=0):
    """Escribe el .dat del modelo completo (models/itc19_complete/modelo.mod):
    seccionamiento + scheduling + distribuciones ITC en una sola instancia."""

    def write_set(f, name, items):
        f.write(f"set {name} := " + " ".join(str(i) for i in items) + ";\n")

    CLASSES = [act for course in COURSES for config in course.configs
               for subpart in config.subparts for act in subpart.classes]

    ### --- registro de timesets: (days, start, length, weeks) -> id.
    # Clases y salones comparten el registro, así un timeset repetido es un solo elemento de TIMESETS.
    registry: dict[tuple, int] = {}
    def ts_id(ts) -> int:
        key = (tuple(ts.days), ts.start, ts.length, tuple(ts.weeks))
        if key not in registry:
            registry[key] = len(registry) + 1
        return registry[key]

    ### --- salones de cada clase (online -> salón ficticio)
    class_rooms = {act.id: ([room.id for room in act.rooms] if act.rooms else [fict_room])
                   for act in CLASSES}
    rooms_used = sorted({r for rs in class_rooms.values() for r in rs})
    room_by_id = {room.id: room for room in ROOMS}
    online_count = sum(1 for act in CLASSES if not act.rooms)

    stem = Path(dat_path).name.removesuffix("_complete.dat")

    with open(dat_path, "w") as f:

        ### --- Archivos de salida de modelo.run
        f.write(f'param SUMMARY_FILEPATH := "{stem}_complete_summary.csv";\n')
        f.write(f'param SOLUTION_FILEPATH := "{stem}_complete_solution.csv";\n')
        f.write(f'param ENROLLMENT_FILEPATH := "{stem}_complete_enrollment.csv";\n')
        f.write(f'param CONFLICT_FILEPATH := "{stem}_complete_conflicts.csv";\n')
        f.write(f'param DIST_FILEPATH := "{stem}_complete_distributions.csv";\n\n')

        ### --- Seccionamiento: estudiantes, cursos, configuraciones, subpartes, clases
        write_set(f, "S", [s.id for s in STUDENTS])
        write_set(f, "C", [c.id for c in COURSES])
        for s in STUDENTS:
            write_set(f, f"Cs[{s.id}]", [c.id for c in dict.fromkeys(s.courses)])
        for course in COURSES:
            write_set(f, f"K[{course.id}]", [config.id for config in course.configs])
        for course in COURSES:
            for config in course.configs:
                write_set(f, f"P[{course.id},{config.id}]", [sub.id for sub in config.subparts])
        for course in COURSES:
            for config in course.configs:
                for sub in config.subparts:
                    write_set(f, f"A[{course.id},{config.id},{sub.id}]", [act.id for act in sub.classes])
        f.write("\n")

        # (hijo, padre)
        f.write("set PARENT := ")
        for act in CLASSES:
            if act.parent is not None:
                parent_id = act.parent.id if isinstance(act.parent, itc.Class) else int(act.parent)
                f.write(f"({act.id},{parent_id}) ")
        f.write(";\n\n")

        ### --- Salones
        f.write(f"param FICT := {fict_room};\n")
        for act in CLASSES:
            write_set(f, f"R[{act.id}]", class_rooms[act.id])
        f.write("\n")

        f.write("param limit :=\n")
        for act in CLASSES:
            f.write(f"{act.id} {act.limit}\n")
        f.write(";\n\n")

        # el ficticio no limita: cota holgada como en el seccionamiento
        fict_cap = max(1, online_count * len(STUDENTS))
        f.write("param cap :=\n")
        for r in rooms_used:
            f.write(f"{r} {fict_cap if r == fict_room else room_by_id[r].capacity}\n")
        f.write(";\n\n")

        # ITC lista cada tiempo de viaje una sola vez: se escribe en ambos sentidos
        travel = {}
        for room in ROOMS:
            for dest_id, ttime in room.travel_list:
                if room.id in rooms_used and dest_id in rooms_used and ttime > 0:
                    travel[(room.id, dest_id)] = ttime
                    travel[(dest_id, room.id)] = ttime
        f.write("param TRAVEL :=\n")
        for (r, v), ttime in sorted(travel.items()):
            f.write(f"{r} {v} {ttime}\n")
        f.write(";\n\n")

        f.write("param P_Rooms :=\n")
        for act in CLASSES:
            for r_id, pen in act.room_penalty.items():
                if pen > 0:
                    f.write(f"{act.id} {r_id} {pen}\n")
        f.write(";\n\n")

        ### --- Tiempo: timesets de cada clase, indisponibilidad de salones y su definición
        P_time = []
        for act in CLASSES:
            ids = []
            for ts in act.timesets:
                t = ts_id(ts)
                ids.append(t)
                if ts.penalty > 0:
                    P_time.append((act.id, t, ts.penalty))
            write_set(f, f"T[{act.id}]", list(dict.fromkeys(ids)))
        f.write("\n")

        # solo salones usados: así todo timeset escrito pertenece a TIMESETS = A_T union R_T
        for r in rooms_used:
            unav = room_by_id[r].unavail_list if r in room_by_id else []
            write_set(f, f"UNAVAILABLE[{r}]", list(dict.fromkeys(ts_id(ts) for ts in unav)))
        f.write("\n")

        f.write("param P_TimeSet :=\n")
        for a, t, pen in P_time:
            f.write(f"{a} {t} {pen}\n")
        f.write(";\n\n")

        f.write(f"param nrDays := {nm_days};\n")
        f.write(f"param nrWeeks := {nm_weeks};\n")
        f.write(f"param slots := {nm_slots};\n\n")

        for (days, start, length, weeks), t in registry.items():
            write_set(f, f"DAYS[{t}]", days)
            write_set(f, f"WEEKS[{t}]", weeks)
        f.write("\nparam: START LEN :=\n")
        for (days, start, length, weeks), t in registry.items():
            f.write(f"{t} {start} {length}\n")
        f.write(";\n\n")

        ### --- Pesos de optimización (elemento <optimization> del XML)
        f.write(f"param Wt := {weights.get('time', 0)};\n")
        f.write(f"param Wr := {weights.get('room', 0)};\n")
        f.write(f"param Wd := {weights.get('distribution', 0)};\n")
        f.write(f"param Ws := {weights.get('student', 0)};\n\n")

        ### --- Distribuciones: id = posición en el XML (desde 1)
        dist_ids = {id(dist): d for d, dist in enumerate(DISTRIBUTIONS, start=1)}
        write_set(f, "DISTRIBUTIONS", dist_ids.values())
        write_set(f, "HARD", [dist_ids[id(dist)] for dist in DISTRIBUTIONS if dist.required])
        write_set(f, "SOFT", [dist_ids[id(dist)] for dist in DISTRIBUTIONS if not dist.required])

        f.write("param P_Dist :=\n")
        for dist in DISTRIBUTIONS:
            if not dist.required:
                f.write(f"{dist_ids[id(dist)]} {dist.penalty}\n")
        f.write(";\n\n")

        # clases en el orden del XML (Precedence depende de él)
        for dist in DISTRIBUTIONS:
            write_set(f, f"AD[{dist_ids[id(dist)]}]", list(dict.fromkeys(dist.classes)))
        f.write("\n")

        # un subconjunto por tipo; los vacíos se omiten (default {} en el modelo)
        by_type: dict[str, list] = {}
        for dist in DISTRIBUTIONS:
            by_type.setdefault(dist.type, []).append(dist)
        for dtype, dists in by_type.items():
            write_set(f, dtype, [dist_ids[id(dist)] for dist in dists])
        f.write("\n")

        # parámetros de las distribuciones parametrizadas: (tipo, atributo) -> param del modelo
        DIST_PARAMS = {
            "WorkDay":    [("S", "WorkDay_S")],
            "MinGap":     [("G", "MinGap_G")],
            "MaxDays":    [("D", "MaxDays_D")],
            "MaxDayLoad": [("S", "MaxDayLoad_S")],
            "MaxBreaks":  [("R", "MaxBreaks_R"), ("S", "MaxBreaks_S")],
            "MaxBlock":   [("M", "MaxBlock_M"), ("S", "MaxBlock_S")],
        }
        for dtype, attrs in DIST_PARAMS.items():
            if dtype not in by_type:
                continue
            for attr, pname in attrs:
                f.write(f"param {pname} :=\n")
                for dist in by_type[dtype]:
                    f.write(f"{dist_ids[id(dist)]} {getattr(dist, attr)}\n")
                f.write(";\n")
        f.write("\n")


def parse_itc(XML_instance, section_output_path, schedule_output_path, complete=None):
    #np.random.seed(42)
    full_path_input = Path(XML_instance)
    # full_path_output = os.path.join(output_path, f"{full_path_input.stem}.dat")

    try:
        
        ###############################################################################
        ###############################################################################
        ############### --- Base structure reading before sectioning --- ##############
        ###############################################################################
        ###############################################################################
        
        tree = ET.parse(full_path_input)
        root = tree.getroot()
        
        nm_days = int(root.attrib['nrDays'])
        nm_slotsPerDay = int(root.attrib['slotsPerDay'])
        nm_weeks = int(root.attrib['nrWeeks'])

        # pesos de los criterios de optimización: time, room, distribution, student
        WEIGHTS = {k: int(v) for k, v in root.find("optimization").attrib.items()}

        rng = np.random.default_rng(SEED)
        TIMESET_REGISTRY = {}  # (days,start,length,weeks) -> id global
        
        ### --- Read rooms
        rooms = root[1]
        ROOMS: list[itc.Room] = []
        for r in rooms: 
            r_id, cpcty = r.items()
            room = itc.Room(int(r_id[1]), int(cpcty[1]))
            if(len(r) > 0):
                for trav_or_unv in r:
                    if trav_or_unv.tag == "travel":
                        dest, ttime = trav_or_unv.items()
                        room.add_travel_time(int(dest[1]), int(ttime[1]))
                    elif trav_or_unv.tag == "unavailable":
                        unv = trav_or_unv.attrib
                        # bitstring -> índices desde 1 (bit k -> día/semana k+1)
                        formatted_days = [i + 1 for i, ch in enumerate(unv["days"]) if ch == "1"]
                        formatted_weeks = [i + 1 for i, ch in enumerate(unv["weeks"]) if ch == "1"]

                        room.add_unavailability(formatted_days, int(unv["start"]), int(unv["length"]), formatted_weeks)
            ROOMS.append(room)

        ### --- Read courses
        courses = root[2]
        COURSES: list[itc.Course] = []
        for c in courses:
            course_id = int(c.attrib['id'])
            course = itc.Course(course_id)
            for config in c:
                cfg = itc.Config(config.items()[0][1])
                for subpart in config:
                    sub = itc.Subpart(subpart.items()[0][1])
                    for activity in subpart:
                        cell = dict(activity.items())
                        id = int(cell["id"])
                        limit = int(cell["limit"])
                        parent = cell.get("parent", None)
                        if parent is not None:
                            found = 0
                            for parent_subpart in cfg.subparts:
                                for parent_act in parent_subpart.classes:
                                    if parent_act.id == int(parent):
                                        parent = parent_act
                                        found = 1
                                        break
                                if found: 
                                    break

                        room_val = cell.get("room", True)
                        if room_val:
                            room_val = True
                        
                        act = itc.Class(id, limit, parent, room_val)
                        
                        for class_properties in activity:
                            tag = class_properties.tag
                            if tag == "room":
                                if not room_val: continue
                                crtp = dict(class_properties.items())
                                room = [r for r in ROOMS if r.id == int(crtp["id"])]
                                if not room:
                                    continue
                                act.add_room(room[0], int(crtp.get("penalty", 0)))
                            elif tag == "time":
                                timeslots = class_properties.attrib
                                # bitstring -> índices desde 1 (bit k -> día/semana k+1)
                                days = [i + 1 for i, ch in enumerate(timeslots["days"]) if ch == "1"]
                                weeks = [i + 1 for i, ch in enumerate(timeslots["weeks"]) if ch == "1"]
                                start, length = int(timeslots["start"]), int(timeslots["length"])
                                act.add_timeset(days, start, length, weeks, int(timeslots.get("penalty", 0)))
                                key = (tuple(days), start, length, tuple(weeks))
                                if key not in TIMESET_REGISTRY:
                                    TIMESET_REGISTRY[key] = len(TIMESET_REGISTRY) + 1
                        
                        sub.add_class(act)
                    cfg.add_part(sub)
                course.add_config(cfg)
            COURSES.append(course)


        ########################################################
        ################# Distribution Constraints #############
        ########################################################

        distributions = root[3]
        DISTRIBUTIONS: list[itc.Distribution] = []

        DISTRIBUTION_TYPES = {
            "SameStart":      itc.SameStart,
            "SameTime":       itc.SameTime,
            "DifferentTime":  itc.DifferentTime,
            "SameDays":       itc.SameDays,
            "DifferentDays":  itc.DifferentDays,
            "SameWeeks":      itc.SameWeeks,
            "DifferentWeeks": itc.DifferentWeeks,
            "Overlap":        itc.Overlap,
            "NotOverlap":     itc.NotOverlap,
            "SameRoom":       itc.SameRoom,
            "DifferentRoom":  itc.DifferentRoom,
            "SameAttendees":  itc.SameAttendees,
            "Precedence":     itc.Precedence,
            "WorkDay":        itc.WorkDay,
            "MinGap":         itc.MinGap,
            "MaxDays":        itc.MaxDays,
            "MaxDayLoad":     itc.MaxDayLoad,
            "MaxBreaks":      itc.MaxBreaks,
            "MaxBlock":       itc.MaxBlock,
        }

        is_required = lambda attr: attr.get("required", False)

        for dist in distributions:
            attr = dist.attrib

            match = re.match(r"(\w+)(?:\(([\d,]*)\))?$", attr["type"])
            name = match.group(1)
            params = [int(p) for p in match.group(2).split(",")] if match.group(2) else []

            constraint_class = DISTRIBUTION_TYPES[name]

            if is_required(attr):
                constraint = constraint_class(*params, None)
            else:
                constraint = constraint_class(*params, int(attr["penalty"]), False)

            for activity in dist:
                id_class = int(activity.attrib["id"])
                constraint.add_class(id_class)
            

            DISTRIBUTIONS.append(constraint)

        ########################################################
        ########################################################
        ########################################################

        third = nm_slotsPerDay // 3 

        BUCKETS = {
            "morning": (0, third),
            "afternoon": (third, third),
            "evening": (2 * third, nm_slotsPerDay - 2 * third),
        }

        bucket_names = list(BUCKETS)
        
        students = root[4]
        STUDENTS: list[itc.Student] = []
        for student in students:
            cell = student.attrib
            student_id = int(cell["id"])
            new_student = itc.Student(student_id)
            for course in student:
                c_cell = course.attrib
                course_id = int(c_cell['id'])
                COURSE = [c for c in COURSES if c.id == course_id][0]
                new_student.add_course(COURSE)

            load = len(new_student.courses)
            n_days = min(nm_days, max(1, round(nm_days / load)))
            n_buckets = min(len(bucket_names), max(1, round(len(bucket_names) / load)))

            chosen_days = rng.choice(np.arange(1, nm_days + 1), size=n_days, replace=False)
            day_mask = "".join("1" if d in chosen_days else "0" for d in range(1, nm_days + 1))

            for bname in rng.choice(bucket_names, size=n_buckets):
                bstart, blen = BUCKETS[str(bname)]
                bend = bstart + blen
                min_len   = max(1, blen // 3)
                win_len   = int(rng.integers(min_len, blen + 1))
                win_start = int(rng.integers(bstart, bend - win_len + 1))
                new_student.add_timeset(day_mask, win_start, win_len, nm_weeks)
            STUDENTS.append(new_student)
        
        logger.info("Finalizado guardado en estructuras...")
    except FileNotFoundError as e:
        logger.error(f"No se pudo encontrar archivo: {e}")

    ### --- Rama modelo completo (itc19_complete): escribe solo su .dat y termina
    if complete is not None:
        os.makedirs(complete, exist_ok=True)
        complete_dat = os.path.join(complete, f"{full_path_input.stem}_complete.dat")
        write_itc_complete(complete_dat, ROOMS, COURSES, DISTRIBUTIONS, STUDENTS,
                           nm_days, nm_weeks, nm_slotsPerDay, WEIGHTS)
        logger.info(f"Instancia del modelo completo creada: {complete_dat}")
        return

    SECTIONING_INSTANCE = os.path.join(section_output_path, f"{full_path_input.stem}_sectioning.dat")

    ###############################################################################
    ###############################################################################
    ################## --- Writing sectioning problem instance --- ################
    ###############################################################################
    ###############################################################################

    logger.info("Comenzando escritura para problema de seccionamiento")

    FICT_ROOM = 0
    room_cap = {room.id: room.capacity for room in ROOMS}

    with open(SECTIONING_INSTANCE, "w") as file_section:

        ### --- Output filenames
        file_section.write(f'param SECTION_FILEPATH:="{full_path_input.stem}_sections.csv";\n')
        file_section.write(f'param PENDING_FILEPATH:="{full_path_input.stem}_pending.csv";\n')
        file_section.write(f'param DETAIL_FILEPATH:="{full_path_input.stem}_detail.csv";\n')

        ### --- Student set
        file_section.write("set S:=\n")
        for s in STUDENTS:
            file_section.write(f"{s.id} ")
        file_section.write(";\n\n")

        ### --- Course set
        file_section.write("set C:=\n")
        for c in COURSES:
            file_section.write(f"{c.id} ")
        file_section.write(";\n\n")
        
        # --- Course preference set
        for student in STUDENTS:
            file_section.write(f"set Cs[{student.id}] :=\n")
            for course in dict.fromkeys(student.courses):
                file_section.write(f"{course.id} ")
            file_section.write(";\n")
        file_section.write("\n")

        # --- Course configuration set
        for course in COURSES:
            file_section.write(f"set CONFIG[{course.id}] :=\n")
            for config in course.configs:
                file_section.write(f"{config.id} ")
            file_section.write(";\n")
        file_section.write("\n")

        # --- Config subparts set
        for course in COURSES:
            for config in course.configs:
                file_section.write(f"set PART[{course.id},{config.id}] :=\n")
                for subpart in config.subparts:
                    file_section.write(f"{subpart.id} ")
                file_section.write(";\n")
        file_section.write("\n")

        # --- Activities for each subpart
        for course in COURSES:
            for config in course.configs:
                for subpart in config.subparts:
                    file_section.write(f"set A[{course.id},{config.id},{subpart.id}] :=\n")
                    for activity in subpart.classes:
                        file_section.write(f"{activity.id} ")
                    file_section.write(";\n")
        file_section.write("\n")

        # --- Adequate rooms per activity
        rooms_used = set()
        online_count = 0
        for course in COURSES:
            for config in course.configs:
                for subpart in config.subparts:
                    for activity in subpart.classes:
                        file_section.write(f"set R[{activity.id}] :=\n")
                        if activity.rooms:
                            for room in activity.rooms:
                                file_section.write(f"{room.id} ")
                                rooms_used.add(room.id)
                        else:
                            file_section.write(f"{FICT_ROOM} ")
                            rooms_used.add(FICT_ROOM)
                            online_count+=1
                        file_section.write(";\n")
        file_section.write("\n")

        # --- Activity limit
        file_section.write("param limit :=\n")
        for course in COURSES:
            for config in course.configs:
                for subpart in config.subparts:
                    for activity in subpart.classes:
                        file_section.write(f"{activity.id} {activity.limit}\n")
        file_section.write(";\n\n")

        # --- room cap
        FICT_CAP = online_count * len(STUDENTS)
        file_section.write("param cap :=\n")
        for room_id in sorted(rooms_used):
            cap = FICT_CAP if room_id == FICT_ROOM else room_cap[room_id]
            file_section.write(f"{room_id} {cap}\n")
        file_section.write(";\n\n")

        # --- Parent-child relationships (child, parent)
        file_section.write("set PARENT :=\n")
        for course in COURSES:
            for config in course.configs:
                for subpart in config.subparts:
                    for activity in subpart.classes:
                        if activity.parent is not None:
                            parent_id = (activity.parent.id
                                         if isinstance(activity.parent, itc.Class)
                                         else int(activity.parent))
                            file_section.write(f"({activity.id},{parent_id}) ")
        file_section.write(";\n")

    logger.info("Instancia de seccionamiento creada con éxito!")
    logger.info("Creando instancia de calendarización...")
    
    ###############################################################################
    ###############################################################################
    #################### --- Writing data to schedule files --- ####################
    ###############################################################################
    ###############################################################################

    ACTIVITY_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_activities.csv")
    ACTIVITY_ROOMS_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_act_rooms.csv")
    ACTIVITY_TIMESETS_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_act_timeset.csv")
    TIMESETS_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_timesets.csv")
    ROOMS_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_rooms.csv")
    TRAVEL_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_travel.csv")
    META_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_meta.csv")
    PRECEDENCE_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_precedence.csv")
    STUDENT_PREFERENCE_FILEPATH = os.path.join(schedule_output_path, f"{full_path_input.stem}_student_preference.csv")

    with open(ACTIVITY_FILEPATH, "w") as f:
        f.write("id_course;id_config;id_subpart;id_activity;limit;parent\n")
        for course in COURSES:
            for config in course.configs:
                for subpart in config.subparts:
                    for act in subpart.classes:
                        if act.parent is None:
                            parent = ""
                        elif isinstance(act.parent, itc.Class):
                            parent = act.parent.id
                        else:
                            parent = int(act.parent)
                        f.write(f"{course.id};{config.id};{subpart.id};{act.id};{act.limit};{parent}\n")

    with open(ACTIVITY_ROOMS_FILEPATH, "w") as f:
        f.write("id_activity;id_room\n")
        for course in COURSES:
            for config in course.configs:
                for subpart in config.subparts:
                    for act in subpart.classes:
                        if act.rooms:
                            for room in act.rooms:
                                f.write(f"{act.id};{room.id}\n")
                        else:
                            f.write(f"{act.id};{FICT_ROOM}\n")

    with open(ACTIVITY_TIMESETS_FILEPATH, "w") as f:
        f.write("id_activity;id_timeset\n")
        for course in COURSES:
            for config in course.configs:
                for subpart in config.subparts:
                    for act in subpart.classes:
                        for (days, start, length, weeks, penalty) in act.timesets:
                            ts_id = TIMESET_REGISTRY[(days, start, length, weeks)]
                            f.write(f"{act.id};{ts_id}\n")

    with open(TIMESETS_FILEPATH, "w") as f:
        f.write("id_timeset;days;start;length;weeks\n")
        for (days, start, length, weeks), ts_id in TIMESET_REGISTRY.items():
            f.write(f"{ts_id};{days};{start};{length};{weeks}\n")

    with open(ROOMS_FILEPATH, "w") as f:
        f.write("id_room;capacity\n")
        for room in ROOMS:
            f.write(f"{room.id};{room.capacity}\n")
        f.write(f"{FICT_ROOM};{FICT_CAP}\n")

    with open(TRAVEL_FILEPATH, "w") as f:
        f.write("id_room_from;id_room_to;travel\n")
        for room in ROOMS:
            for (dest_id, ttime) in room.travel_list:
                f.write(f"{room.id};{dest_id};{ttime}\n")

    with open(META_FILEPATH,"w") as f:
        f.write("nrDays;nrWeeks;slots;nm_students;fict_room\n")
        f.write(f"{nm_days};{nm_weeks};{nm_slotsPerDay};{len(STUDENTS)};{FICT_ROOM}\n")

    with open(PRECEDENCE_FILEPATH, "w") as f:
        f.write("id_dist;position;id_activity\n")
        idx = 0
        for dist in root[3]:
            if dist.attrib.get("type") != "Precedence":
                continue
            class_ids = [int(c.attrib["id"]) for c in dist if c.tag == "class"]
            for pos, cid in enumerate(class_ids):
                f.write(f"{idx};{pos};{cid}\n")
            idx += 1
    
    with open(STUDENT_PREFERENCE_FILEPATH, "w") as f:
        f.write("id_student;days;start;length;weeks\n")
        for s in STUDENTS:
            for (days, start, length, weeks) in s.timesets:
                f.write(f"{s.id};{days};{start};{length};{weeks}\n")

    logger.info("Archivos de scheduling creados!")
    
    return

def itc_scheduling_cleaner(instance_stem):
    
    import pandas as pd
    from collections import defaultdict
    from itertools import combinations
    from math import comb

    RESULTS_DIR = "itc19_results"
    BASE_SCHEDULING_DIR = os.path.join("itc19_reduced_instances","schedule")

    SECTION_DEFINITION_FILEPATH = os.path.join(RESULTS_DIR, "sectioning", f"{instance_stem}_sections.csv")
    STUDENT_SECTION_DETAIL = os.path.join(RESULTS_DIR, "sectioning", f"{instance_stem}_detail.csv")

    ACTIVITY_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_activities.csv")
    ACTIVITY_ROOMS_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_act_rooms.csv")
    ACTIVITY_TIMESETS_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_act_timeset.csv")
    TIMESETS_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_timesets.csv")
    ROOMS_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_rooms.csv")
    TRAVEL_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_travel.csv")
    META_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_meta.csv")
    PRECEDENCE_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_precedence.csv")
    STUDENT_PREFERENCE_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_student_preference.csv")

    OUTPUT_FILEPATH = os.path.join(BASE_SCHEDULING_DIR, f"{instance_stem}_scheduling.dat")

    ### --- lectura ---

    df_sections  = pd.read_csv(SECTION_DEFINITION_FILEPATH, sep=";")
    df_detail    = pd.read_csv(STUDENT_SECTION_DETAIL, sep=";")
    df_act_rooms = pd.read_csv(ACTIVITY_ROOMS_FILEPATH, sep=";")
    df_act_ts    = pd.read_csv(ACTIVITY_TIMESETS_FILEPATH, sep=";")
    df_timesets  = pd.read_csv(TIMESETS_FILEPATH, sep=";", dtype={"days": str, "weeks": str})
    df_rooms     = pd.read_csv(ROOMS_FILEPATH, sep=";")
    df_travel    = pd.read_csv(TRAVEL_FILEPATH, sep=";")
    df_meta      = pd.read_csv(META_FILEPATH, sep=";")
    df_prec      = pd.read_csv(PRECEDENCE_FILEPATH, sep=";")
    df_pref      = pd.read_csv(STUDENT_PREFERENCE_FILEPATH, sep=";", dtype={"days": str, "weeks": str})

    meta = df_meta.iloc[0]
    nrDays    = int(meta["nrDays"]);  nrWeeks     = int(meta["nrWeeks"])
    slots     = int(meta["slots"]);   nm_students = int(meta["nm_students"])
    FICT_ROOM = int(meta["fict_room"])

    used = set(df_sections["id_activity"].astype(int))
    hierarchy, NS = {}, {}
    for _, r in df_sections.iterrows():
        c, k, p, a = int(r.id_course), int(r.id_config), int(r.id_subpart), int(r.id_activity)
        hierarchy.setdefault(c, {}).setdefault(k, {}).setdefault(p, []).append(a)
        NS[a] = int(r.nm_students)

    # ---------- R[a], T[a] (solo usadas) ----------
    R = defaultdict(list)
    for _, r in df_act_rooms[df_act_rooms.id_activity.isin(used)].iterrows():
        R[int(r.id_activity)].append(int(r.id_room))
    T = defaultdict(list)
    for _, r in df_act_ts[df_act_ts.id_activity.isin(used)].iterrows():
        T[int(r.id_activity)].append(int(r.id_timeset))

    used_ts = {t for a in used for t in T[a]}
    TS = {}
    for _, r in df_timesets[df_timesets.id_timeset.isin(used_ts)].iterrows():
        d = [i + 1 for i, ch in enumerate(r.days)  if ch == '1']
        w = [i + 1 for i, ch in enumerate(r.weeks) if ch == '1']
        TS[int(r.id_timeset)] = (d, w, int(r.start), int(r.length))

    # ---------- salones usados + cap + TIME ----------
    ROOMS = sorted({rm for a in used for rm in R[a]})
    rooms_set = set(ROOMS)
    cap_all = dict(zip(df_rooms.id_room.astype(int), df_rooms.capacity.astype(int)))
    TIME = {}
    for _, r in df_travel.iterrows():
        a_r, b_r = int(r.id_room_from), int(r.id_room_to)
        if a_r in rooms_set and b_r in rooms_set:
            TIME[(a_r, b_r)] = int(r.travel)

    # ---------- inscripciones A_s / estudiantes por actividad ----------
    A_s = defaultdict(set)
    students_in_act = defaultdict(set)
    for _, r in df_detail.iterrows():
        s, a = int(r.id_student), int(r.id_activity)
        if a in used:
            A_s[s].add(a)
            students_in_act[a].add(s)

    S_count = nm_students
    
    # ---------- W_col (pesos de tope, a<b) ----------
    W_col = defaultdict(float)
    for s, acts in A_s.items():
        k = len(acts)
        if k < 2:
            continue
        w = 1.0 / (S_count * comb(k, 2))
        for a, b in combinations(sorted(acts), 2):
            W_col[(a, b)] += w

    # ---------- ventanas no-go por estudiante ----------
    nogo = defaultdict(list)
    for _, r in df_pref.iterrows():
        d  = {i + 1 for i, ch in enumerate(r.days)  if ch == '1'}
        wk = {i + 1 for i, ch in enumerate(r.weeks) if ch == '1'}
        st = int(r.start)
        nogo[int(r.id_student)].append((d, wk, st, st + int(r.length)))

    def hits(tdays, tweeks, tstart, tend, win):
        wd, ww, ws, we = win
        if wd.isdisjoint(tdays) or ww.isdisjoint(tweeks):
            return False
        return tstart < we and ws < tend
    
    W_time = {}
    for a in used:
        for t in T[a]:
            d, w, st, ln = TS[t]
            tdays, tweeks, tstart, tend = set(d), set(w), st, st + ln
            tot = 0.0
            for s in students_in_act[a]:
                if any(hits(tdays, tweeks, tstart, tend, win) for win in nogo.get(s, ())):
                    ls = len(A_s[s])
                    if ls:
                        tot += 1.0 / ls
            if tot > 0:
                W_time[(a, t)] = tot / S_count

    # ---------- precedencia -> AFTER/target/Prereq (orden total, solo usadas) ----------
    AFTER = []  # (target, [prereqs])
    if not df_prec.empty:
        for _, grp in df_prec.groupby("id_dist"):
            chain = [int(x) for x in grp.sort_values("position").id_activity if int(x) in used]
            for i in range(1, len(chain)):
                AFTER.append((chain[i], chain[:i]))
    
    # ---------- escritura .dat ----------
    def fmt(members):
        return " ".join(str(m) for m in members)

    with open(OUTPUT_FILEPATH, "w") as f:
        write_sigmas(f)
        f.write("\n")
        f.write(f'param SCHEDULE_FILEPATH := "{instance_stem}_schedule.csv" ;\n\n')

        f.write(f"param nrDays := {nrDays} ;\n")
        f.write(f"param nrWeeks := {nrWeeks} ;\n")
        f.write(f"param slots := {slots} ;\n\n")

        f.write("set C := " + fmt(hierarchy.keys()) + " ;\n\n")
        for c in hierarchy:
            f.write(f"set K[{c}] := " + fmt(hierarchy[c].keys()) + " ;\n")
        f.write("\n")
        for c in hierarchy:
            for k in hierarchy[c]:
                f.write(f"set P[{c},{k}] := " + fmt(hierarchy[c][k].keys()) + " ;\n")
        f.write("\n")
        for c in hierarchy:
            for k in hierarchy[c]:
                for p in hierarchy[c][k]:
                    f.write(f"set A_SECTIONED[{c},{k},{p}] := " + fmt(hierarchy[c][k][p]) + " ;\n")
        f.write("\n")

        for a in sorted(used):
            f.write(f"set R[{a}] := " + fmt(R[a]) + " ;\n")
        f.write("\n")
        for a in sorted(used):
            f.write(f"set T[{a}] := " + fmt(T[a]) + " ;\n")
        f.write("\n")

        for t in sorted(TS):
            f.write(f"set DAYS[{t}] := " + fmt(TS[t][0]) + " ;\n")
        f.write("\n")
        for t in sorted(TS):
            f.write(f"set WEEKS[{t}] := " + fmt(TS[t][1]) + " ;\n")
        f.write("\n")
        f.write("param START :=\n")
        for t in sorted(TS):
            f.write(f"{t} {TS[t][2]}\n")
        f.write(";\n\n")
        f.write("param LEN :=\n")
        for t in sorted(TS):
            f.write(f"{t} {TS[t][3]}\n")
        f.write(";\n\n")

        f.write("param NS :=\n")
        for a in sorted(used):
            f.write(f"{a} {NS[a]}\n")
        f.write(";\n\n")

        f.write("param cap :=\n")
        for r in ROOMS:
            f.write(f"{r} {cap_all[r]}\n")
        f.write(";\n\n")

        if TIME:
            f.write("param TIME :=\n")
            for (a_r, b_r), tt in TIME.items():
                f.write(f"{a_r} {b_r} {tt}\n")
            f.write(";\n\n")

        if W_col:
            f.write("param W_col :=\n")
            for (a, b), v in W_col.items():
                f.write(f"{a} {b} {v:.10g}\n")
            f.write(";\n\n")

        if W_time:
            f.write("param W_time :=\n")
            for (a, t), v in W_time.items():
                f.write(f"{a} {t} {v:.10g}\n")
            f.write(";\n\n")

        if AFTER:
            f.write("set AFTER := " + fmt(range(1, len(AFTER) + 1)) + " ;\n\n")
            f.write("param target :=\n")
            for i, (tgt, _) in enumerate(AFTER, start=1):
                f.write(f"{i} {tgt}\n")
            f.write(";\n\n")
            for i, (_, prereqs) in enumerate(AFTER, start=1):
                f.write(f"set Prereq[{i}] := " + fmt(prereqs) + " ;\n")
            f.write("\n")

    logger.info(f"Instancia de scheduling creada.")

    return

def parse_sori(nm_students, nm_courses, nm_rooms, nm_timeslots, rho, sigma_class, output_path):
    out_file = Path(f"{output_path}")
    students = np.arange(1, nm_students+1, dtype=int)
    courses = np.arange(1, nm_courses+1, dtype=int)
    rooms = np.arange(1, nm_rooms+1, dtype=int)

    logger.info("Generating sets and parameters...")

    # Generate timeslots
    n_days = 5
    blocks = [f"{i}_{i+1}" for i in range(1,nm_timeslots,2)]
    T = []
    for day in range(1,n_days+1):
        for id_block in blocks:
            T.append(f"{day}_{id_block}")
    
    T = np.array(T)

    # Generate activities for courses and final activities set
    n_activities_per_course = np.random.randint(2,4, nm_courses, dtype=int)
    n_activities_per_course = { c : n_activities_per_course[idx] for idx, c in enumerate(courses)}
    Ac = { int(c) : [f"{c}_{n_act+1}" for n_act in np.arange(n_acts)] for c, n_acts in n_activities_per_course.items()}

    activities = list(Ac.values())
    activities = [x for xs in activities for x in xs]

    # Generate room availability for activities
    n_rooms_per_activity = np.random.randint(1, (nm_rooms+1) // 1.5, len(activities))
    n_rooms_per_activity = {a : n_rooms_per_activity[idx] for idx, a in enumerate(activities)}

    Ra = { a : sorted(np.random.choice(rooms, n_rooms, replace=False).tolist()) for a, n_rooms in n_rooms_per_activity.items()}
    
    # Generate student course demand

    n_courses_per_student = np.random.randint(3, 7, nm_students)
    n_courses_per_student = { e : n_courses_per_student[idx] for idx, e in enumerate(students)}

    Cs = { int(e) : sorted(np.random.choice(courses, n_courses, replace=False).tolist()) for e, n_courses in n_courses_per_student.items()}

    # Generate student timeslot demand
    n_timeslots_per_student = np.random.randint(3, T.size // 3, nm_students)
    n_timeslots_per_student = { e: n_timeslots_per_student[idx] for idx, e in enumerate(students)}

    Ts = { int(e) : T[sorted(np.random.choice(np.arange(T.size), n_tslots, replace=False).tolist())].tolist() for e, n_tslots in n_timeslots_per_student.items()}

    # kmin and kmax
    wmin = .5
    kmin = { int(e) : int(np.floor(wmin * n_courses_per_student[e])) for e in students}
    kmax = { int(e) : int(n_courses_per_student[e]) for e in students}

    logger.info("DONE")
    with open(out_file, "w") as dat_file:
        logger.info(f"\tWritting to {output_path}")

        write_sigmas(dat_file)

        logger.info("\tWritting set of students...")
        dat_file.write("set S:=\n")
        for e in students:
            dat_file.write(f"{int(e)} ")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting set of courses...")
        dat_file.write("set C:=\n")
        for c in courses:
            dat_file.write(f"{int(c)} ")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting set of activities...")
        dat_file.write("set A:=\n")
        for act in activities:
            dat_file.write(f"{act} ")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting set of Timeslots...")
        dat_file.write("set T:=\n")
        for i, ts in enumerate(T.tolist()):
            dat_file.write(f"{ts} ")
            if (i+1) % (5 * (nm_timeslots / 10)) == 0:
                dat_file.write("\n")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting set of rooms...")
        dat_file.write("set R:=\n")
        for r in rooms:
            dat_file.write(f"{int(r)} ")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting set of course activities...")
        for c, acts in Ac.items():
            dat_file.write(f"set Ac[{c}]:=\n")
            for a in acts:
                dat_file.write(f"{a} ")
            dat_file.write(";\n")
        dat_file.write("\n")
        logger.info("DONE")
        
        logger.info("\tWritting set of student course preferenes...")
        for e, courses in Cs.items():
            dat_file.write(f"set Cs[{e}]:=\n")
            for c in courses:
                dat_file.write(f"{c} ")
            dat_file.write(";\n")
        dat_file.write("\n")
        logger.info("DONE")

        logger.info("\tWritting set of room availbalities...")
        for a, rooms in Ra.items():
            dat_file.write(f"set Ra[{a}]:=\n")
            for r in rooms:
                dat_file.write(f"{r} ")
            dat_file.write(";\n")
        dat_file.write("\n")
        logger.info("DONE")

        logger.info("\tWritting set of student timeslot preferences...")
        for s, tslots in Ts.items():
            dat_file.write(f"set Ts[{s}]:=\n")
            for ts in tslots:
                dat_file.write(f"{ts} ")
            dat_file.write(";\n")
        dat_file.write("\n")
        logger.info("DONE")

        logger.info("\tWritting room capacity...")
        dat_file.write("param rho:=\n")
        
        for r in np.arange(1,nm_rooms+1):
            dat_file.write(f"{r} {rho}\n")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting course capacity...")
        dat_file.write("param sigma_class:=\n")
        for c in np.arange(1,nm_courses+1):
            dat_file.write(f"{int(c)} {sigma_class}\n")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting kmin...")
        dat_file.write("param kmin:=\n")
        for s, k in kmin.items():
            dat_file.write(f"{s} {k}\n")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("\tWritting kmax...")
        dat_file.write("param kmax:=\n")
        for s, k in kmax.items():
            dat_file.write(f"{s} {k}\n")
        dat_file.write(";\n\n")
        logger.info("DONE")

        logger.info("Instancia creada con éxito!")

def create_preference(students, courses, timeslots, p_courses, p_tslot):
    Cs = {}
    Ts = {}
    Ts_sc = {}
    
    n_courses = len(courses)
    course_probs = p_courses if isinstance(p_courses, np.ndarray) else [p_courses]*n_courses
    for s in students:
        n_courses_student = np.random.randint(5,8)
        Cs[s] = np.random.choice(courses, n_courses_student, replace=False, p=course_probs)
        n_ts_student = np.random.randint(2, 5)
        Ts[s] = np.random.choice(timeslots, n_ts_student, replace=False, p=[p_tslot]*len(timeslots))
        max_cap = 2 * n_courses_student
        max_cap = min(max_cap, len(timeslots))
        n_ts_student = np.random.randint(2,max_cap)
        Ts_sc[s] = np.random.choice(timeslots, n_ts_student, replace=False, p=[p_tslot]*len(timeslots))
        
    # Course demand, timeslot prefs, expanded timeslot prefs
    return Cs, Ts, Ts_sc


def parse_probabilistic(output_path):
    import itertools
    instance_props = [None]*2
    
    n_rooms = 5
    n_blocks = 10
    n_days = 2
    
    T = [f"{day}_{b}_{b+1}" for day, b in itertools.product(range(1,n_days+1), range(1,n_blocks,2))]
    instance_props[0] = (n_rooms, T, 0)

    dict_cases = {}

    freq = lambda x: x / np.sum(x)

    ### --- 50% capacity
    n_courses = 12
    n_students = 84
    C = np.arange(1,n_courses+1)
    S = np.arange(1,n_students+1)

    ### --- case 1: each course and timeslot have the same prob. of being chosen
    p_courses = 1/n_courses
    p_tslot = 1/len(T)
    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)

    dict_cases[0] = (C, S, Cs, Ts)
    dict_cases[1] = (C, S, Cs, Ts_sc)

    ### --- case 2: courses follow a multinomial distribution over the total ammount of students
    rng = np.random.default_rng()
    p = rng.multinomial(n_students, [1/12]*12)
    p_courses = freq(p)

    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)
    
    dict_cases[2] = (C, S, Cs, Ts)
    dict_cases[3] = (C, S, Cs, Ts_sc)
    
    ### --- 80% capacity
    n_courses = 20
    n_students = 140
    C = np.arange(1,n_courses+1)
    S = np.arange(1,n_students+1)

    ### --- case 1
    p_courses = 1/n_courses

    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)
    dict_cases[4] = (C, S, Cs, Ts)
    dict_cases[5] = (C, S, Cs, Ts_sc)

    ### --- case 2: courses follow a multinomial distribution over the total ammount of students
    rng = np.random.default_rng()
    p = rng.multinomial(n_students, [1/n_courses]*n_courses)
    p_courses = freq(p)

    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)
    dict_cases[6] = (C, S, Cs, Ts)
    dict_cases[7] = (C, S, Cs, Ts_sc)
    
    ### --- bigger demand and infrastructure
    
    ### activity capacity = 50 * (20 / 2) * 5 = 50 * 50 = 2500 activities
    n_rooms = 50
    n_blocks = 20
    n_days = 5
    T = [f"{day}_{b}_{b+1}" for day, b in itertools.product(range(1,n_days+1), range(1,n_blocks,2))]
    
    ### --- each room has a max capacity of 60 students
    rho = 60
    
    instance_props[1] = (n_rooms, T, rho)
    
    ### --- 50% capacity, 1250 activities
    n_courses = 625
    n_students = 1500
    
    C = np.arange(1,n_courses+1)
    S = np.arange(1,n_students+1)
    p_tslot = 1/len(T)
    
    ### case 1
    p_courses = 1/n_courses
    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)
    dict_cases[8] = (C, S, Cs, Ts_sc)
    
    ### case 2
    rng = np.random.default_rng()
    p = rng.multinomial(n_students, [p_courses]*n_courses)
    p_courses = freq(p)
    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)
    dict_cases[9] = (C, S, Cs, Ts_sc)
    
    ### --- 80% capacity, 2000 activities
    n_courses = 1000
    n_students = 2400

    C = np.arange(1,n_courses+1)
    S = np.arange(1,n_students+1)
    
    ### --- case 1
    p_courses = 1/n_courses
    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)
    dict_cases[10] = (C, S, Cs, Ts_sc)
    
    ### --- case 2
    rng = np.random.default_rng()
    p = rng.multinomial(n_students, [p_courses]*n_courses)
    p_courses = freq(p)
    Cs, Ts, Ts_sc = create_preference(S,C,T,p_courses,p_tslot)
    dict_cases[11] = (C, S, Cs, Ts_sc)

    ### --- Write instances
    for i in range(12):
        out_file = Path(f"{output_path}/instance_prob{i+1}.dat")
        with open(out_file, "w") as dat_file:
            logger.info(f"\tWritting to {out_file}")
            write_sigmas(dat_file)
            dat_file.write("\n")
            idx_props = int(i > 7)
            nm_rooms, T, rho = instance_props[idx_props]
            courses, students, Cs, Ts = dict_cases[i]
            
            Sc = {}
            discard_courses = []
            for course in courses:
                Sc[course] = [s for s in Cs if course in Cs[s]]
                if len(Sc[course]) == 0:
                    discard_courses.append(course)
            courses = list(set(courses) - set(discard_courses))
            courses.sort()
            sigma_class = { c : len(Sc[c]) for c in courses }

            rooms = np.arange(1, nm_rooms+1)

            Ac = {c : [2*c - 1, 2*c] for c in courses}
            activities = np.array(list(Ac.values())).flatten().astype(int)
            
            Ra = {}
            if nm_rooms == 5:
                Ra = { a : rooms for a in activities }
            else:
                for a in activities:
                    rooms_for_act = np.random.randint(1,7)
                    Ra[a] = np.random.choice(rooms, rooms_for_act, replace=False)
            
            if rho == 0:
                rho = max(sigma_class.values())

            kmin = {s : int(len(Cs[s]) * 0.5) for s in students}
            kmax = {s : len(Cs[s]) for s in students}

            logger.info("\tWritting set of students...")
            dat_file.write("set S:=\n")
            for e in students:
                dat_file.write(f"{int(e)} ")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting set of courses...")
            dat_file.write("set C:=\n")
            for c in courses:
                dat_file.write(f"{int(c)} ")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting set of activities...")
            dat_file.write("set A:=\n")
            for act in activities:
                dat_file.write(f"{act} ")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting set of Timeslots...")
            dat_file.write("set T:=\n")
            for i, ts in enumerate(T):
                dat_file.write(f"{ts} ")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting set of rooms...")
            dat_file.write("set R:=\n")
            for r in rooms:
                dat_file.write(f"{int(r)} ")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting set of course activities...")
            for c, acts in Ac.items():
                dat_file.write(f"set Ac[{c}]:=\n")
                for a in acts:
                    dat_file.write(f"{a} ")
                dat_file.write(";\n")
            dat_file.write("\n")
            logger.info("DONE")
            
            logger.info("\tWritting set of student course preferenes...")
            for e, s_courses in Cs.items():
                dat_file.write(f"set Cs[{e}]:=\n")
                for c in s_courses:
                    dat_file.write(f"{c} ")
                dat_file.write(";\n")
            dat_file.write("\n")
            logger.info("DONE")

            logger.info("\tWritting set of room availbalities...")
            for a, rooms in Ra.items():
                dat_file.write(f"set Ra[{a}]:=\n")
                for r in rooms:
                    dat_file.write(f"{r} ")
                dat_file.write(";\n")
            dat_file.write("\n")
            logger.info("DONE")

            logger.info("\tWritting set of student timeslot preferences...")
            for s, tslots in Ts.items():
                dat_file.write(f"set Ts[{s}]:=\n")
                for ts in tslots:
                    dat_file.write(f"{ts} ")
                dat_file.write(";\n")
            dat_file.write("\n")
            logger.info("DONE")

            logger.info("\tWritting room capacity...")
            dat_file.write("param rho:=\n")
            
            for r in np.arange(1,n_rooms+1):
                dat_file.write(f"{r} {rho}\n")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting course capacity...")
            dat_file.write("param sigma_class:=\n")
            for c in courses:
                dat_file.write(f"{int(c)} {sigma_class[c]}\n")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting kmin...")
            dat_file.write("param kmin:=\n")
            for s, k in kmin.items():
                dat_file.write(f"{s} {k}\n")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("\tWritting kmax...")
            dat_file.write("param kmax:=\n")
            for s, k in kmax.items():
                dat_file.write(f"{s} {k}\n")
            dat_file.write(";\n\n")
            logger.info("DONE")

            logger.info("Instancia creada con éxito!")

ALGS_LIT = Literal['sori', 'itc', 'prob']
def main(alg: ALGS_LIT, args_dict):

    algs: dict[ALGS_LIT, Callable] = {
        "sori": ("Empezando a crear instancia con algoritmo SORI...", parse_sori),
        "itc": ("Empezando a crear instancia con algoritmo para archivos de la ITC...", parse_itc),
        "prob": ("Creando instancias probabilisticas...", parse_probabilistic)
    }

    msg, func = algs[alg]
    logger.info(msg)
    print(args_dict)
    func(**args_dict)

if __name__ == "__main__":
    
    import argparse
    import threading

    parser = argparse.ArgumentParser(
        prog="General Instance Parser"
    )

    subparser = parser.add_subparsers(dest="algorithm", required=True)

    parser_sori = subparser.add_parser("sori")
    parser_itc = subparser.add_parser("itc")
    parser_prob = subparser.add_parser("prob")

    # SORI algorithm arguments
    parser_sori.add_argument("nm_students", type=int)
    parser_sori.add_argument("nm_courses", type=int)
    parser_sori.add_argument("nm_rooms", type=int)
    parser_sori.add_argument("nm_timeslots", type=int)
    parser_sori.add_argument("rho", type=int)
    parser_sori.add_argument("sigma_class", type=int)
    parser_sori.add_argument("output_path")

    # ITC algorithm arguments
    parser_itc.add_argument("XML_instance", nargs="?")
    parser_itc.add_argument("section_output_path", nargs="?")
    parser_itc.add_argument("schedule_output_path", nargs="?")
    parser_itc.add_argument("--clear", action="store_true")
    # instancia del modelo completo (models/itc19_complete); opcionalmente el directorio de salida
    parser_itc.add_argument("--complete", nargs="?", metavar="OUTPUT_DIR", default=None,
                            const=os.path.join("itc19_reduced_instances", "complete"))

    # Probabilistic instance arguments
    parser_prob.add_argument("output_path", type=str)

    args = parser.parse_args()

    args_dict = vars(args).copy()
    alg = args_dict.pop("algorithm")

    if alg == "itc" and args_dict.pop("clear", False):
        instance = args_dict.get("XML_instance")
        if not instance:
            parser.error("itc --clear requires isnstance name.")
        stem = Path(instance).stem
        thread = threading.Thread(name="Schedule cleaner", target=itc_scheduling_cleaner,
                                  args=(stem,))
    else:
        thread = threading.Thread(name="Instance parser", target=main,
                              args=(alg, args_dict))
    
    thread.start()
    thread.join()
    