package dev.keoned.academyschedule.data

data class Lesson(
    val time: String,
    val subject: String,
    val type: String,
    val teacher: String,
    val room: String,
)

data class DaySchedule(
    val isoDate: String,
    val date: String,
    val weekday: String,
    val lessons: List<Lesson>,
)

data class ScheduleData(
    val updatedAt: String,
    val groupsList: List<String>,
    val groups: Map<String, List<DaySchedule>>,
)
