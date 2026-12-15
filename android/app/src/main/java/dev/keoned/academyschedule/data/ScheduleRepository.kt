package dev.keoned.academyschedule.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class ScheduleRepository(context: Context) {

    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    companion object {
        private const val PREFS_NAME = "academy_schedule_prefs"
        private const val KEY_CACHED_JSON = "cached_schedule_json"
        private const val KEY_SELECTED_GROUP = "selected_group"
        private const val KEY_DARK_THEME = "dark_theme_enabled"
        private const val KEY_THEME_SET = "dark_theme_is_set"

        // Основная и резервная ссылки на schedule.json в репозитории keoned-dev
        private val SCHEDULE_URLS = listOf(
            "https://raw.githubusercontent.com/keoned-dev/academy-schedule/main/schedule.json",
            "https://cdn.jsdelivr.net/gh/keoned-dev/academy-schedule@main/schedule.json",
        )
    }

    fun getSelectedGroup(): String? = prefs.getString(KEY_SELECTED_GROUP, null)

    fun saveSelectedGroup(group: String) {
        prefs.edit().putString(KEY_SELECTED_GROUP, group).apply()
    }

    fun getSavedDarkTheme(defaultDark: Boolean): Boolean {
        return if (prefs.getBoolean(KEY_THEME_SET, false)) {
            prefs.getBoolean(KEY_DARK_THEME, defaultDark)
        } else {
            defaultDark
        }
    }

    fun saveDarkTheme(isDark: Boolean) {
        prefs.edit()
            .putBoolean(KEY_THEME_SET, true)
            .putBoolean(KEY_DARK_THEME, isDark)
            .apply()
    }

    fun loadCachedSchedule(): ScheduleData? {
        val raw = prefs.getString(KEY_CACHED_JSON, null) ?: return null
        return runCatching { parseScheduleJson(raw) }.getOrNull()
    }

    suspend fun fetchFreshSchedule(): Result<ScheduleData> = withContext(Dispatchers.IO) {
        var lastError: Throwable? = null
        for (urlStr in SCHEDULE_URLS) {
            try {
                val url = URL("$urlStr?t=${System.currentTimeMillis()}")
                val conn = (url.openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 12_000
                    readTimeout = 15_000
                    setRequestProperty("Accept", "application/json")
                    setRequestProperty("Cache-Control", "no-cache")
                }
                val code = conn.responseCode
                if (code in 200..299) {
                    val body = conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
                    conn.disconnect()
                    val parsed = parseScheduleJson(body)
                    prefs.edit().putString(KEY_CACHED_JSON, body).apply()
                    return@withContext Result.success(parsed)
                } else {
                    conn.disconnect()
                    lastError = IllegalStateException("HTTP $code")
                }
            } catch (t: Throwable) {
                lastError = t
            }
        }
        Result.failure(lastError ?: IllegalStateException("Не удалось загрузить расписание"))
    }

    private fun parseScheduleJson(raw: String): ScheduleData {
        val root = JSONObject(raw)
        val updatedAt = root.optString("updated_at", "")
        val groupsObj = root.optJSONObject("groups") ?: JSONObject()

        val groupsMap = mutableMapOf<String, List<DaySchedule>>()
        val groupNames = mutableListOf<String>()

        val groupKeys = groupsObj.keys()
        while (groupKeys.hasNext()) {
            val groupName = groupKeys.next()
            groupNames.add(groupName)

            val daysObj = groupsObj.optJSONObject(groupName) ?: continue
            val daysList = mutableListOf<DaySchedule>()
            val dateKeys = daysObj.keys()
            while (dateKeys.hasNext()) {
                val isoDate = dateKeys.next()
                val dayJson = daysObj.optJSONObject(isoDate) ?: continue
                val dateLabel = dayJson.optString("date", isoDate)
                val weekday = dayJson.optString("weekday", "")
                val lessonsArr = dayJson.optJSONArray("lessons")

                val lessons = mutableListOf<Lesson>()
                if (lessonsArr != null) {
                    for (i in 0 until lessonsArr.length()) {
                        val item = lessonsArr.optJSONObject(i) ?: continue
                        lessons.add(
                            Lesson(
                                time = item.optString("time", ""),
                                subject = item.optString("subject", ""),
                                type = item.optString("type", ""),
                                teacher = item.optString("teacher", ""),
                                room = item.optString("room", ""),
                            )
                        )
                    }
                }
                daysList.add(
                    DaySchedule(
                        isoDate = isoDate,
                        date = dateLabel,
                        weekday = weekday,
                        lessons = lessons,
                    )
                )
            }
            daysList.sortBy { it.isoDate }
            groupsMap[groupName] = daysList
        }

        groupNames.sort()
        return ScheduleData(
            updatedAt = updatedAt,
            groupsList = groupNames,
            groups = groupsMap,
        )
    }
}
