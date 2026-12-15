package dev.keoned.academyschedule.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import dev.keoned.academyschedule.R

// --- БАЗОВЫЕ ЦВЕТА (Тёмная тема) ---
val DarkBg = Color(0xFF0E1117)
val DarkSurface = Color(0xFF171B24)
val DarkSurfaceVariant = Color(0xFF212735)
val DarkPrimary = Color(0xFF5B8DEF)
val DarkOnPrimary = Color(0xFFFFFFFF)
val DarkTextPrimary = Color(0xFFF1F4F9)
val DarkTextSecondary = Color(0xFF9AA4B6)
val DarkOutline = Color(0xFF2B3345)

// --- БАЗОВЫЕ ЦВЕТА (Светлая тема) ---
val LightBg = Color(0xFFF4F6FA)
val LightSurface = Color(0xFFFFFFFF)
val LightSurfaceVariant = Color(0xFFE9EEF7)
val LightPrimary = Color(0xFF1E4E8C)
val LightOnPrimary = Color(0xFFFFFFFF)
val LightTextPrimary = Color(0xFF131924)
val LightTextSecondary = Color(0xFF5D687A)
val LightOutline = Color(0xFFD8E0EC)

// --- АКЦЕНТЫ ПО ТИПАМ ЗАНЯТИЙ ---
val BadgeLecture = Color(0xFF3B82F6)   // ЛК — синий
val BadgePractice = Color(0xFF10B981)  // ПЗ / ЛАБ / СЕМ — изумрудный
val BadgeExam = Color(0xFFF59E0B)      // ЭКЗ / ЗАЧ / КОНС — янтарный
val BadgeOther = Color(0xFF64748B)     // Прочее — серо-синий
val LiveNowGreen = Color(0xFF22C55E)   // Индикатор «Идёт сейчас»

private val AcademyDarkColors = darkColorScheme(
    primary = DarkPrimary,
    onPrimary = DarkOnPrimary,
    primaryContainer = Color(0xFF1D355E),
    onPrimaryContainer = Color(0xFFD6E4FF),
    secondary = Color(0xFF7FA6F6),
    background = DarkBg,
    onBackground = DarkTextPrimary,
    surface = DarkSurface,
    onSurface = DarkTextPrimary,
    surfaceVariant = DarkSurfaceVariant,
    onSurfaceVariant = DarkTextSecondary,
    outline = DarkOutline,
    outlineVariant = Color(0xFF222836),
)

private val AcademyLightColors = lightColorScheme(
    primary = LightPrimary,
    onPrimary = LightOnPrimary,
    primaryContainer = Color(0xFFDCE8FA),
    onPrimaryContainer = Color(0xFF102A4C),
    secondary = Color(0xFF3366B0),
    background = LightBg,
    onBackground = LightTextPrimary,
    surface = LightSurface,
    onSurface = LightTextPrimary,
    surfaceVariant = LightSurfaceVariant,
    onSurfaceVariant = LightTextSecondary,
    outline = LightOutline,
    outlineVariant = Color(0xFFE3E8F2),
)

// --- ШРИФТ ONEST ---
val AppFontFamily: FontFamily = FontFamily(
    Font(R.font.onest_regular, FontWeight.Normal),
    Font(R.font.onest_medium, FontWeight.Medium),
    Font(R.font.onest_semibold, FontWeight.SemiBold),
    Font(R.font.onest_bold, FontWeight.Bold),
)

val AcademyTypography = Typography(
    headlineSmall = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.Bold,
        fontSize = 22.sp,
        lineHeight = 28.sp,
        letterSpacing = (-0.3).sp,
    ),
    titleLarge = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.Bold,
        fontSize = 20.sp,
        lineHeight = 26.sp,
        letterSpacing = (-0.2).sp,
    ),
    titleMedium = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 16.sp,
        lineHeight = 22.sp,
    ),
    titleSmall = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.Medium,
        fontSize = 14.sp,
        lineHeight = 20.sp,
    ),
    bodyLarge = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.Normal,
        fontSize = 15.sp,
        lineHeight = 21.sp,
    ),
    bodyMedium = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.Normal,
        fontSize = 13.sp,
        lineHeight = 18.sp,
    ),
    bodySmall = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.Normal,
        fontSize = 12.sp,
        lineHeight = 16.sp,
    ),
    labelLarge = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 14.sp,
        lineHeight = 20.sp,
    ),
    labelMedium = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.SemiBold,
        fontSize = 12.sp,
        lineHeight = 16.sp,
    ),
    labelSmall = TextStyle(
        fontFamily = AppFontFamily,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 14.sp,
    ),
)

@Composable
fun AcademyScheduleTheme(
    darkTheme: Boolean,
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) AcademyDarkColors else AcademyLightColors,
        typography = AcademyTypography,
        content = content,
    )
}
