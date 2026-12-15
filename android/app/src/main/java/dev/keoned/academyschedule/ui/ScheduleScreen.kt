package dev.keoned.academyschedule.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.CalendarToday
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.DarkMode
import androidx.compose.material.icons.rounded.Email
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.Language
import androidx.compose.material.icons.rounded.LightMode
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.WifiOff
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import dev.keoned.academyschedule.data.DaySchedule
import dev.keoned.academyschedule.data.Lesson
import dev.keoned.academyschedule.data.ScheduleRepository
import dev.keoned.academyschedule.ui.theme.BadgeExam
import dev.keoned.academyschedule.ui.theme.BadgeLecture
import dev.keoned.academyschedule.ui.theme.BadgeOther
import dev.keoned.academyschedule.ui.theme.BadgePractice
import dev.keoned.academyschedule.ui.theme.LiveNowGreen
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter

private val MONTHS_SHORT_RU = arrayOf(
    "янв", "фев", "мар", "апр", "май", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек"
)

private val MONTHS_FULL_GEN_RU = arrayOf(
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря"
)

private val WEEKDAYS_FULL_RU = mapOf(
    "Пн" to "Понедельник",
    "Вт" to "Вторник",
    "Ср" to "Среда",
    "Чт" to "Четверг",
    "Пт" to "Пятница",
    "Сб" to "Суббота",
    "Вс" to "Воскресенье",
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ScheduleScreen(
    repository: ScheduleRepository,
    isDarkTheme: Boolean,
    onToggleTheme: () -> Unit,
) {
    val scope = rememberCoroutineScope()

    var scheduleData by remember { mutableStateOf(repository.loadCachedSchedule()) }
    var selectedGroup by remember { mutableStateOf(repository.getSelectedGroup()) }
    var selectedIsoDate by remember { mutableStateOf<String?>(null) }
    var isRefreshing by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf<String?>(null) }
    var isOfflineCache by remember { mutableStateOf(false) }
    var showGroupPicker by remember { mutableStateOf(false) }
    var showFeedbackDialog by remember { mutableStateOf(false) }

    val todayIso = remember { LocalDate.now().format(DateTimeFormatter.ISO_LOCAL_DATE) }

    fun pickDefaultDate(days: List<DaySchedule>): String? {
        if (days.isEmpty()) return null
        val exactOrNext = days.firstOrNull { it.isoDate >= todayIso }
        return exactOrNext?.isoDate ?: days.last().isoDate
    }

    fun refreshFromNetwork() {
        if (isRefreshing) return
        scope.launch {
            isRefreshing = true
            errorMessage = null
            val res = repository.fetchFreshSchedule()
            res.onSuccess { fresh ->
                scheduleData = fresh
                isOfflineCache = false
                if (selectedGroup == null) {
                    showGroupPicker = true
                } else if (selectedGroup !in fresh.groupsList && fresh.groupsList.isNotEmpty()) {
                    showGroupPicker = true
                }
            }.onFailure { err ->
                if (scheduleData != null) {
                    isOfflineCache = true
                } else {
                    errorMessage = err.message ?: "Проверьте подключение к интернету"
                }
            }
            isRefreshing = false
        }
    }

    LaunchedEffect(Unit) {
        if (scheduleData != null && selectedGroup == null) {
            showGroupPicker = true
        }
        refreshFromNetwork()
    }

    val groupDays: List<DaySchedule> = remember(scheduleData, selectedGroup) {
        val g = selectedGroup ?: return@remember emptyList()
        scheduleData?.groups?.get(g).orEmpty()
    }

    val dateRowState = rememberLazyListState()
    LaunchedEffect(groupDays, selectedGroup) {
        if (groupDays.isNotEmpty()) {
            val targetDate = if (selectedIsoDate != null && groupDays.any { it.isoDate == selectedIsoDate }) {
                selectedIsoDate
            } else {
                pickDefaultDate(groupDays)
            }
            selectedIsoDate = targetDate
            val idx = groupDays.indexOfFirst { it.isoDate == targetDate }
            if (idx >= 0) {
                dateRowState.animateScrollToItem(maxOf(0, idx - 1))
            }
        } else {
            selectedIsoDate = null
        }
    }

    val currentDay = remember(groupDays, selectedIsoDate) {
        groupDays.firstOrNull { it.isoDate == selectedIsoDate }
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                    titleContentColor = MaterialTheme.colorScheme.onBackground,
                ),
                title = {
                    Column {
                        Text(
                            text = "Расписание Академии",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Spacer(modifier = Modifier.height(2.dp))
                        Surface(
                            onClick = { showGroupPicker = true },
                            shape = RoundedCornerShape(10.dp),
                            color = MaterialTheme.colorScheme.primaryContainer,
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(
                                    text = selectedGroup ?: "Выбрать группу",
                                    style = MaterialTheme.typography.titleMedium,
                                    color = MaterialTheme.colorScheme.onPrimaryContainer,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Spacer(modifier = Modifier.width(2.dp))
                                Icon(
                                    imageVector = Icons.Rounded.KeyboardArrowDown,
                                    contentDescription = "Сменить группу",
                                    tint = MaterialTheme.colorScheme.onPrimaryContainer,
                                    modifier = Modifier.size(18.dp),
                                )
                            }
                        }
                    }
                },
                actions = {
                    IconButton(onClick = { refreshFromNetwork() }, enabled = !isRefreshing) {
                        if (isRefreshing) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(20.dp),
                                strokeWidth = 2.dp,
                            )
                        } else {
                            Icon(
                                imageVector = Icons.Rounded.Refresh,
                                contentDescription = "Обновить",
                            )
                        }
                    }
                    IconButton(onClick = onToggleTheme) {
                        Icon(
                            imageVector = if (isDarkTheme) Icons.Rounded.LightMode else Icons.Rounded.DarkMode,
                            contentDescription = "Сменить тему",
                        )
                    }
                    IconButton(onClick = { showFeedbackDialog = true }) {
                        Icon(
                            imageVector = Icons.Rounded.Info,
                            contentDescription = "О приложении и обратная связь",
                        )
                    }
                },
            )
        },
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
        ) {
            val updatedAt = scheduleData?.updatedAt.orEmpty()
            if (isOfflineCache || updatedAt.isNotEmpty()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (isOfflineCache) {
                            Icon(
                                imageVector = Icons.Rounded.WifiOff,
                                contentDescription = null,
                                tint = BadgeExam,
                                modifier = Modifier.size(14.dp),
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = "Оффлайн-кэш • $updatedAt",
                                style = MaterialTheme.typography.labelSmall,
                                color = BadgeExam,
                            )
                        } else {
                            Text(
                                text = "Обновлено: $updatedAt",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }

                    val defaultDay = remember(groupDays) { pickDefaultDate(groupDays) }
                    if (defaultDay != null && selectedIsoDate != defaultDay) {
                        Text(
                            text = if (defaultDay == todayIso) "Сегодня" else "Ближайший день",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier
                                .clip(RoundedCornerShape(6.dp))
                                .clickable {
                                    selectedIsoDate = defaultDay
                                    val idx = groupDays.indexOfFirst { it.isoDate == defaultDay }
                                    if (idx >= 0) {
                                        scope.launch { dateRowState.animateScrollToItem(maxOf(0, idx - 1)) }
                                    }
                                }
                                .padding(horizontal = 6.dp, vertical = 2.dp),
                        )
                    }
                }
            }

            if (groupDays.isNotEmpty()) {
                LazyRow(
                    state = dateRowState,
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    itemsIndexed(groupDays, key = { _, d -> d.isoDate }) { _, day ->
                        DateChip(
                            day = day,
                            isSelected = day.isoDate == selectedIsoDate,
                            isToday = day.isoDate == todayIso,
                            onClick = { selectedIsoDate = day.isoDate },
                        )
                    }
                }
            }

            when {
                scheduleData == null && isRefreshing -> {
                    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            CircularProgressIndicator()
                            Spacer(modifier = Modifier.height(12.dp))
                            Text(
                                text = "Загружаем расписание...",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }

                scheduleData == null && errorMessage != null -> {
                    EmptyStateBox(
                        title = "Не удалось загрузить расписание",
                        subtitle = errorMessage ?: "Проверьте интернет и попробуйте снова",
                        buttonText = "Повторить",
                        onAction = { refreshFromNetwork() },
                    )
                }

                selectedGroup == null -> {
                    EmptyStateBox(
                        title = "Выберите учебную группу",
                        subtitle = "Выбор сохранится, и расписание будет открываться сразу для вашей группы",
                        buttonText = "Выбрать группу",
                        onAction = { showGroupPicker = true },
                    )
                }

                currentDay == null -> {
                    EmptyStateBox(
                        title = "Нет данных по группе $selectedGroup",
                        subtitle = "На сайте академии пока нет актуальных пар для этой группы",
                        buttonText = "Сменить группу",
                        onAction = { showGroupPicker = true },
                    )
                }

                else -> {
                    LazyColumn(
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 28.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        item(key = "day_header_${currentDay.isoDate}") {
                            DayTitleBanner(day = currentDay, isToday = currentDay.isoDate == todayIso)
                        }

                        if (currentDay.lessons.isEmpty()) {
                            item {
                                Text(
                                    text = "В этот день пар нет — можно выдохнуть.",
                                    style = MaterialTheme.typography.bodyLarge,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    modifier = Modifier.padding(top = 12.dp),
                                )
                            }
                        } else {
                            items(currentDay.lessons) { lesson ->
                                val status = if (currentDay.isoDate == todayIso) {
                                    getLessonTimeStatus(lesson.time)
                                } else {
                                    LessonStatus.NONE
                                }
                                LessonCard(lesson = lesson, status = status)
                            }
                        }
                    }
                }
            }
        }
    }

    if (showGroupPicker) {
        GroupPickerDialog(
            groups = scheduleData?.groupsList.orEmpty(),
            selectedGroup = selectedGroup,
            onSelect = { group ->
                selectedGroup = group
                repository.saveSelectedGroup(group)
                selectedIsoDate = null
                showGroupPicker = false
            },
            onDismiss = { showGroupPicker = false },
        )
    }

    if (showFeedbackDialog) {
        FeedbackDialog(onDismiss = { showFeedbackDialog = false })
    }
}

@Composable
private fun DateChip(
    day: DaySchedule,
    isSelected: Boolean,
    isToday: Boolean,
    onClick: () -> Unit,
) {
    val parsed = remember(day.isoDate) { runCatching { LocalDate.parse(day.isoDate) }.getOrNull() }
    val dayNum = parsed?.dayOfMonth?.toString() ?: day.date.take(2)
    val monthShort = parsed?.let { MONTHS_SHORT_RU[it.monthValue - 1] } ?: ""

    val bgColor = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface
    val textColor = if (isSelected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface
    val subTextColor = if (isSelected) {
        MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.8f)
    } else {
        MaterialTheme.colorScheme.onSurfaceVariant
    }
    val border = when {
        isSelected -> null
        isToday -> BorderStroke(1.5.dp, MaterialTheme.colorScheme.primary)
        else -> BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    }

    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(14.dp),
        color = bgColor,
        border = border,
    ) {
        Column(
            modifier = Modifier
                .width(62.dp)
                .padding(vertical = 8.dp, horizontal = 4.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(
                text = day.weekday.ifEmpty { "—" },
                style = MaterialTheme.typography.labelSmall,
                color = subTextColor,
            )
            Spacer(modifier = Modifier.height(2.dp))
            Text(
                text = dayNum,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = textColor,
            )
            if (monthShort.isNotEmpty()) {
                Text(
                    text = monthShort,
                    style = MaterialTheme.typography.labelSmall,
                    color = subTextColor,
                )
            }
            if (isToday) {
                Spacer(modifier = Modifier.height(3.dp))
                Box(
                    modifier = Modifier
                        .size(5.dp)
                        .clip(CircleShape)
                        .background(if (isSelected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.primary)
                )
            }
        }
    }
}

@Composable
private fun DayTitleBanner(day: DaySchedule, isToday: Boolean) {
    val parsed = remember(day.isoDate) { runCatching { LocalDate.parse(day.isoDate) }.getOrNull() }
    val fullWeekday = WEEKDAYS_FULL_RU[day.weekday] ?: day.weekday
    val prettyDate = if (parsed != null) {
        "${parsed.dayOfMonth} ${MONTHS_FULL_GEN_RU[parsed.monthValue - 1]}"
    } else {
        day.date
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = "$fullWeekday, $prettyDate",
                style = MaterialTheme.typography.titleLarge,
                color = MaterialTheme.colorScheme.onBackground,
            )
            if (isToday) {
                Spacer(modifier = Modifier.width(8.dp))
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.primaryContainer,
                ) {
                    Text(
                        text = "Сегодня",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onPrimaryContainer,
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                    )
                }
            }
        }
        Text(
            text = formatLessonsCount(day.lessons.size),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

private enum class LessonStatus { NONE, LIVE, UPCOMING }

private fun getLessonTimeStatus(timeStr: String): LessonStatus {
    val match = Regex("""(\d{1,2})[.:](\d{2})\s*[-–—]\s*(\d{1,2})[.:](\d{2})""").find(timeStr) ?: return LessonStatus.NONE
    return try {
        val start = LocalTime.of(match.groupValues[1].toInt(), match.groupValues[2].toInt())
        val end = LocalTime.of(match.groupValues[3].toInt(), match.groupValues[4].toInt())
        val now = LocalTime.now()
        when {
            !now.isBefore(start) && !now.isAfter(end) -> LessonStatus.LIVE
            now.isBefore(start) && now.plusMinutes(40).isAfter(start) -> LessonStatus.UPCOMING
            else -> LessonStatus.NONE
        }
    } catch (_: Exception) {
        LessonStatus.NONE
    }
}

private fun badgeColorForType(type: String): Color {
    return when (type.uppercase()) {
        "ЛК" -> BadgeLecture
        "ПЗ", "ЛАБ", "СЕМ" -> BadgePractice
        "ЭКЗ", "ЭКЗАМЕН", "ЗАЧ", "ЗАЧЕТ", "ЗАЧЁТ", "ДИФ.ЗАЧ", "КОНС", "КОНСУЛЬТАЦИЯ" -> BadgeExam
        else -> BadgeOther
    }
}

@Composable
private fun LessonCard(
    lesson: Lesson,
    status: LessonStatus,
) {
    val accentColor = if (status == LessonStatus.LIVE) LiveNowGreen else badgeColorForType(lesson.type)
    val border = if (status == LessonStatus.LIVE) {
        BorderStroke(1.5.dp, LiveNowGreen)
    } else {
        BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    }

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = border,
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(IntrinsicSize.Min),
        ) {
            Box(
                modifier = Modifier
                    .width(5.dp)
                    .fillMaxHeight()
                    .background(accentColor),
            )

            Column(
                modifier = Modifier
                    .weight(1f)
                    .padding(horizontal = 14.dp, vertical = 12.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Rounded.Schedule,
                            contentDescription = null,
                            tint = if (status == LessonStatus.LIVE) LiveNowGreen else MaterialTheme.colorScheme.primary,
                            modifier = Modifier.size(15.dp),
                        )
                        Spacer(modifier = Modifier.width(5.dp))
                        Text(
                            text = lesson.time.replace(".", ":"),
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.Bold,
                            color = if (status == LessonStatus.LIVE) LiveNowGreen else MaterialTheme.colorScheme.primary,
                        )
                        if (status == LessonStatus.LIVE) {
                            Spacer(modifier = Modifier.width(6.dp))
                            Surface(
                                shape = RoundedCornerShape(6.dp),
                                color = LiveNowGreen.copy(alpha = 0.16f),
                            ) {
                                Text(
                                    text = "Идёт сейчас",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = LiveNowGreen,
                                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                                )
                            }
                        } else if (status == LessonStatus.UPCOMING) {
                            Spacer(modifier = Modifier.width(6.dp))
                            Surface(
                                shape = RoundedCornerShape(6.dp),
                                color = MaterialTheme.colorScheme.primaryContainer,
                            ) {
                                Text(
                                    text = "Скоро",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onPrimaryContainer,
                                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                                )
                            }
                        }
                    }

                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        if (lesson.type.isNotEmpty()) {
                            Surface(
                                shape = RoundedCornerShape(6.dp),
                                color = badgeColorForType(lesson.type).copy(alpha = 0.16f),
                            ) {
                                Text(
                                    text = lesson.type,
                                    style = MaterialTheme.typography.labelSmall,
                                    fontWeight = FontWeight.Bold,
                                    color = badgeColorForType(lesson.type),
                                    modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                                )
                            }
                        }
                        if (lesson.room.isNotEmpty()) {
                            Surface(
                                shape = RoundedCornerShape(6.dp),
                                color = MaterialTheme.colorScheme.surfaceVariant,
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Icon(
                                        imageVector = Icons.Rounded.LocationOn,
                                        contentDescription = null,
                                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                        modifier = Modifier.size(12.dp),
                                    )
                                    Spacer(modifier = Modifier.width(2.dp))
                                    Text(
                                        text = lesson.room,
                                        style = MaterialTheme.typography.labelSmall,
                                        fontWeight = FontWeight.SemiBold,
                                        color = MaterialTheme.colorScheme.onSurface,
                                    )
                                }
                            }
                        }
                    }
                }

                Spacer(modifier = Modifier.height(8.dp))

                Text(
                    text = lesson.subject,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )

                if (lesson.teacher.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(6.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Rounded.Person,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(15.dp),
                        )
                        Spacer(modifier = Modifier.width(5.dp))
                        Text(
                            text = lesson.teacher,
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun EmptyStateBox(
    title: String,
    subtitle: String,
    buttonText: String,
    onAction: () -> Unit,
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .padding(32.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(
                imageVector = Icons.Rounded.CalendarToday,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(44.dp),
            )
            Spacer(modifier = Modifier.height(14.dp))
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                textAlign = TextAlign.Center,
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = subtitle,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            Spacer(modifier = Modifier.height(18.dp))
            Button(onClick = onAction, shape = RoundedCornerShape(12.dp)) {
                Text(text = buttonText)
            }
        }
    }
}

@Composable
private fun GroupPickerDialog(
    groups: List<String>,
    selectedGroup: String?,
    onSelect: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    var query by remember { mutableStateOf("") }
    val filtered = remember(groups, query) {
        if (query.isBlank()) groups
        else groups.filter { it.contains(query.trim(), ignoreCase = true) }
    }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Surface(
            modifier = Modifier
                .fillMaxWidth(0.92f)
                .heightIn(max = 560.dp),
            shape = RoundedCornerShape(22.dp),
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 6.dp,
        ) {
            Column(modifier = Modifier.padding(18.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = "Выберите группу",
                        style = MaterialTheme.typography.titleLarge,
                    )
                    IconButton(onClick = onDismiss) {
                        Icon(imageVector = Icons.Rounded.Close, contentDescription = "Закрыть")
                    }
                }

                Spacer(modifier = Modifier.height(8.dp))

                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("Например: ОЮБ-11-1") },
                    leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
                    trailingIcon = {
                        if (query.isNotEmpty()) {
                            IconButton(onClick = { query = "" }) {
                                Icon(Icons.Rounded.Close, contentDescription = "Очистить")
                            }
                        }
                    },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                )

                Spacer(modifier = Modifier.height(12.dp))

                if (filtered.isEmpty()) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 32.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = if (groups.isEmpty()) "Список групп ещё загружается..." else "Группа не найдена",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                } else {
                    LazyColumn(
                        modifier = Modifier.weight(1f, fill = false),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        items(filtered, key = { it }) { group ->
                            val isSelected = group == selectedGroup
                            Surface(
                                onClick = { onSelect(group) },
                                shape = RoundedCornerShape(12.dp),
                                color = if (isSelected) {
                                    MaterialTheme.colorScheme.primaryContainer
                                } else {
                                    MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)
                                },
                            ) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(horizontal = 14.dp, vertical = 12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Icon(
                                            imageVector = Icons.Rounded.School,
                                            contentDescription = null,
                                            tint = if (isSelected) {
                                                MaterialTheme.colorScheme.onPrimaryContainer
                                            } else {
                                                MaterialTheme.colorScheme.onSurfaceVariant
                                            },
                                            modifier = Modifier.size(18.dp),
                                        )
                                        Spacer(modifier = Modifier.width(10.dp))
                                        Text(
                                            text = group,
                                            style = MaterialTheme.typography.titleMedium,
                                            color = if (isSelected) {
                                                MaterialTheme.colorScheme.onPrimaryContainer
                                            } else {
                                                MaterialTheme.colorScheme.onSurface
                                            },
                                        )
                                    }
                                    if (isSelected) {
                                        Icon(
                                            imageVector = Icons.Rounded.Check,
                                            contentDescription = "Выбрано",
                                            tint = MaterialTheme.colorScheme.onPrimaryContainer,
                                            modifier = Modifier.size(18.dp),
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun FeedbackDialog(onDismiss: () -> Unit) {
    val context = LocalContext.current

    fun openUri(uri: String) {
        runCatching {
            val intent = Intent(Intent.ACTION_VIEW, Uri.parse(uri))
            context.startActivity(intent)
        }
    }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Surface(
            modifier = Modifier.fillMaxWidth(0.9f),
            shape = RoundedCornerShape(22.dp),
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 6.dp,
        ) {
            Column(modifier = Modifier.padding(20.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column {
                        Text(
                            text = "Расписание Академии",
                            style = MaterialTheme.typography.titleLarge,
                        )
                        Text(
                            text = "Версия 1.0 • БАГСУ",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    IconButton(onClick = onDismiss) {
                        Icon(imageVector = Icons.Rounded.Close, contentDescription = "Закрыть")
                    }
                }

                Spacer(modifier = Modifier.height(10.dp))

                Text(
                    text = "Нашли ошибку в расписании или есть идея, как сделать приложение удобнее? Напишите разработчику:",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )

                Spacer(modifier = Modifier.height(14.dp))

                ContactItemCard(
                    icon = Icons.AutoMirrored.Rounded.Send,
                    title = "Telegram",
                    subtitle = "@keoned",
                    onClick = { openUri("https://t.me/keoned") },
                )

                Spacer(modifier = Modifier.height(8.dp))

                ContactItemCard(
                    icon = Icons.Rounded.Email,
                    title = "Электронная почта",
                    subtitle = "keoned.biz@gmail.com",
                    onClick = {
                        openUri("mailto:keoned.biz@gmail.com?subject=${Uri.encode("Расписание Академии — обратная связь")}")
                    },
                )

                Spacer(modifier = Modifier.height(12.dp))
                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                Spacer(modifier = Modifier.height(12.dp))

                ContactItemCard(
                    icon = Icons.Rounded.Language,
                    title = "Официальный сайт БАГСУ",
                    subtitle = "Открыть PDF-расписание в браузере",
                    onClick = { openUri("https://bagsurb.ru/index.php/education/raspisanie-zanatij") },
                )

                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                ) {
                    TextButton(onClick = onDismiss) {
                        Text("Закрыть")
                    }
                }
            }
        }
    }
}

@Composable
private fun ContactItemCard(
    icon: ImageVector,
    title: String,
    subtitle: String,
    onClick: () -> Unit,
) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.primaryContainer),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.onPrimaryContainer,
                    modifier = Modifier.size(18.dp),
                )
            }
            Spacer(modifier = Modifier.width(12.dp))
            Column {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
        }
    }
}

private fun formatLessonsCount(count: Int): String {
    val mod10 = count % 10
    val mod100 = count % 100
    val word = when {
        mod10 == 1 && mod100 != 11 -> "пара"
        mod10 in 2..4 && mod100 !in 12..14 -> "пары"
        else -> "пар"
    }
    return "$count $word"
}
