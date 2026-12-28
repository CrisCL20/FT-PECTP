import itertools

class TimeSet:
    id_iter = itertools.count(start=1)

    def __init__(self,days,start,length,weeks):
        self.id = next(TimeSet.id_iter)
        self.days = days
        self.start = start
        self.length = length
        self.end = self.start + self.length
        self.weeks = weeks
        self.penalty = 0

    def set_penalty(self, penalty):
        self.penalty = penalty

class Room:
    def __init__(self, id, capacity: int):
        self.id = id
        self.capacity = capacity
        self.travel_list = []
        self.unavail_list: list[TimeSet] = []

    def add_travel_time(self, dest_id, n_slots: int):
        self.travel_list.append((dest_id, n_slots))
    
    def add_unavailability(self, days: list[int], start: int, length: int, weeks: list[int]):
        self.unavail_list.append(TimeSet(days,start,length, weeks))
    
    def print(self,prefix=""):
        print(prefix+f"Room: {self.id}, cap: {self.capacity}")
        print(prefix+"Travel list:")
        if len(self.travel_list) > 0:
            for travel in self.travel_list:
                dest_id, n_slots = travel
                print(prefix+f"Dest: {dest_id}, time: {n_slots}")
        print(prefix+"Unavailability:")
        if len(self.unavail_list) > 0:
            for unavail in self.unavail_list:
                days, start, length, weeks = unavail
                print(prefix+f"Days: {days}")
                print(prefix+f"Start: {start}, length: {length}")
                print(prefix+f"Weeks: {weeks}")  

class Class:
    def __init__(self, id, limit, parent_id=None, room_val = False):
        self.id = id
        self.limit = limit
        self.rooms: list[Room] = []
        self.room = room_val #Este atributo no está presente en el xml cuando len(rooms) > 0
        self.parent = parent_id
        self.timesets: list = []
        self.room_penalty: dict[int, int] = {} # id_room -> penalty de asignar la clase a ese salón

    def add_room(self, room: Room, penalty: int = 0):
        if not self.room:
            self.room = True
        if room not in self.rooms:
            self.rooms.append(room)
        self.room_penalty[room.id] = penalty
    
    def add_timeset(self, days, start, length, weeks, penalty):
        ts = TimeSet(days,start,length,weeks)
        ts.set_penalty(penalty)
        self.timesets.append(ts)
    
    def print(self,prefix):
        print(f"Class: {self.id}, limit: {self.limit}")
        print("Rooms:")
        for room in self.rooms:
            room.print(prefix+"\t")
        print(f"parent: {self.parent}")
        print(f"timesets: {self.timesets}")
    
    def __str__(self):
        return "{ " + f"id_activity: {self.id}" + " }"
    
    def __repr__(self):
        return self.__str__()

class Subpart:
    def __init__(self, id):
        self.id = id
        self.classes: list[Class] = []
    
    def add_class(self, lect: Class):
        self.classes.append(lect)
        
    def __str__(self):
        return f"Subpart(id={self.id})"
        
    def __repr__(self):
        return self.__str__()

class Config:
    def __init__(self, id):
        self.id = id
        self.subparts: list[Subpart] = []
    def add_part(self, part: Subpart):
        self.subparts.append(part)
        
    def __str__(self):
        return f"Config(id={self.id})"
    
    def __repr__(self):
        return self.__str__()

class Course:
    def __init__(self, id):
        self.id = id
        self.configs: list[Config] = []
    def add_config(self, conf: Config):
        self.configs.append(conf)
    
    def print(self):
        print(f"id: {self.id}")
        print("Configurations:")
        for conf in self.configs:
            print(f"config_id: {conf.id}")
            print("Subparts:")
            for part in conf.subparts:
                print(f"\tpart: {part.id}")
                print("\tClasses:")
                for lect in part.classes:
                    lect.print("\t\t")

    def __str__(self):
        return f"Course(id={self.id})"

    def __repr__(self):
        return self.__str__()

class Student:
    def __init__(self,id):
        self.id = id
        self.courses: list[Course] = []
        self.timesets: list = []
    
    def add_course(self, course: Course):
        self.courses.append(course)

    def add_timeset(self, days, start, length, nm_weeks):
        self.timesets.append((days, start, length, "1"*nm_weeks))
    
    def __str__(self):
        return "{ " + f"id_student: {self.id}" + " }"
        
    def __repr__(self):
        return self.__str__()

class Section:
    id_iter = itertools.count(start=1)
    
    def __init__(self, course: Course, config: Config, activities: list[Class], students: list[Student]):
        self.id = next(Section.id_iter)
        self.course = course
        self.config = config
        self.activities = activities
        self.students = students
    
    def clear(self):
        self.students = []
            
    def __str__(self):
        return "{ " + f"id_section: {self.id}, activities: {self.activities}, students: {self.students}" + " }"
    
    def __repr__(self):
        return self.__str__()


class Distribution:
    def __init__(self, type, penalty, required=True):
        self.type = type
        self.penalty = penalty
        self.required = required
        self.classes: list[int] = []

    def add_class(self, id_activity):
        self.classes.append(id_activity)

class SameStart(Distribution):
    def __init__(self, penalty, required=True):
        super().__init__('SameStart', penalty, required)

class SameTime(Distribution):
    def __init__(self, penalty, required=True):
        super().__init__('SameTime', penalty, required)

class DifferentTime(Distribution):
    def __init__(self, penalty, required=True):
        super().__init__('DifferentTime', penalty, required)

class SameDays(Distribution):
    def __init__(self, penalty, required=True):
        super().__init__('SameDays', penalty, required)

class DifferentDays(Distribution):
    def __init__(self, penalty, required=True):
        super().__init__('DifferentDays', penalty, required)

class SameWeeks(Distribution):
    """One week set is a subset of the other:
    (Ci.weeks & Cj.weeks) == Ci.weeks or (Ci.weeks & Cj.weeks) == Cj.weeks."""
    def __init__(self, penalty, required=True):
        super().__init__('SameWeeks', penalty, required)

class DifferentWeeks(Distribution):
    """No shared week: (Ci.weeks & Cj.weeks) == 0."""
    def __init__(self, penalty, required=True):
        super().__init__('DifferentWeeks', penalty, required)

class Overlap(Distribution):
    """Classes overlap in time:
    (Ci.days & Cj.days) != 0 and (Ci.weeks & Cj.weeks) != 0
    and Ci.start < Cj.end and Cj.start < Ci.end."""
    def __init__(self, penalty, required=True):
        super().__init__('Overlap', penalty, required)

class NotOverlap(Distribution):
    """Classes do NOT overlap in time (negation of Overlap):
    (Ci.days & Cj.days) == 0 or (Ci.weeks & Cj.weeks) == 0
    or Ci.end <= Cj.start or Cj.end <= Ci.start."""
    def __init__(self, penalty, required=True):
        super().__init__('NotOverlap', penalty, required)

class SameAttendees(Distribution):
    """A student can attend both: no time overlap once travel time is added:
    Ci.end + travel(Ci.room, Cj.room) <= Cj.start or
    Cj.end + travel(Cj.room, Ci.room) <= Ci.start or
    (Ci.days & Cj.days) == 0 or (Ci.weeks & Cj.weeks) == 0."""
    def __init__(self, penalty, required=True):
        super().__init__('SameAttendees', penalty, required)

class Precedence(Distribution):
    """Classes must be taught in the listed order: each Ci is entirely before
    the next Cj, compared by weeks, then days, then time of day
    (last meeting of Ci before first meeting of Cj)."""
    def __init__(self, penalty, required=True):
        super().__init__('Precedence', penalty, required)


# --- Room constraints (pairwise) ---

class SameRoom(Distribution):
    """Ci.room == Cj.room."""
    def __init__(self, penalty, required=True):
        super().__init__('SameRoom', penalty, required)

class DifferentRoom(Distribution):
    """Ci.room != Cj.room."""
    def __init__(self, penalty, required=True):
        super().__init__('DifferentRoom', penalty, required)


# --- Parameterized constraints (XML type carries the parameters, e.g. "WorkDay(6)") ---

class WorkDay(Distribution):
    """WorkDay(S): for each pair sharing a day and week, the span from the
    earliest start to the latest end is <= S slots:
    Cj.end - Ci.start <= S and Ci.end - Cj.start <= S."""
    def __init__(self, S, penalty, required=True):
        super().__init__('WorkDay', penalty, required)
        self.S = S

class MinGap(Distribution):
    """MinGap(G): for each pair sharing a day and week there is a gap of at
    least G slots: Ci.end + G <= Cj.start or Cj.end + G <= Ci.start."""
    def __init__(self, G, penalty, required=True):
        super().__init__('MinGap', penalty, required)
        self.G = G

class MaxDays(Distribution):
    """MaxDays(D): the classes meet on at most D distinct days of the week
    combined: bit-count(OR of all Ci.days) <= D."""
    def __init__(self, D, penalty, required=True):
        super().__init__('MaxDays', penalty, required)
        self.D = D

class MaxDayLoad(Distribution):
    """MaxDayLoad(S): for each week and day, the total length of classes
    meeting that day is <= S slots (penalty is averaged over the weeks)."""
    def __init__(self, S, penalty, required=True):
        super().__init__('MaxDayLoad', penalty, required)
        self.S = S

class MaxBreaks(Distribution):
    """MaxBreaks(R, S): for each week and day, merging classes whose gap is
    <= S into blocks, the number of breaks (blocks - 1) is <= R."""
    def __init__(self, R, S, penalty, required=True):
        super().__init__('MaxBreaks', penalty, required)
        self.R = R
        self.S = S

class MaxBlock(Distribution):
    """MaxBlock(M, S): for each week and day, every block (classes whose gap
    is <= S merged) spans at most M slots."""
    def __init__(self, M, S, penalty, required=True):
        super().__init__('MaxBlock', penalty, required)
        self.M = M
        self.S = S