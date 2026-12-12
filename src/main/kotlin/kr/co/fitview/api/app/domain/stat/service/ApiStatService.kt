package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.domain.stat.entity.ApiStat
import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.domain.stat.repository.ApiStatRepository
import kr.co.fitview.api.app.global.redis.service.RedisService
import kr.co.fitview.api.app.global.time.Time
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.LocalDate

@Service
@Transactional(readOnly = true)
class ApiStatService(
    private val apiStatRepository: ApiStatRepository,
    private val redisService: RedisService,
    private val time: Time
) {

    fun increaseApiStat(path: String, method: ApiStatMethod) {
        val statDate = time.nowLocalDate
        val normalizedPath = normalizePath(path)

        redisService.increaseApiStat(
            statDate = statDate,
            method = method,
            path = normalizedPath,
            delta = 1L
        )
    }

    @Transactional
    fun saveAllFromRedis(statDate: LocalDate) {
        val apiStatsMap = redisService.getApiStats(statDate)
        if (apiStatsMap.isEmpty()) return

        val existingStats = apiStatRepository.findAllByStatDate(statDate)
        val existingMap = existingStats.associateBy { Pair(it.method, it.path) }

        val parsedRecords = parseApiStatEntries(apiStatsMap)
        updateExistingStats(existingMap, parsedRecords)
        insertNewStats(statDate, existingMap.keys, parsedRecords)
    }

    private fun parseApiStatEntries(apiStatsMap: Map<String, Long>): List<ApiStatEntry> {
        return apiStatsMap.mapNotNull { (field, count) ->
            val methodStr = field.substringBefore(":")
            val path = field.substringAfter(":")
            val method = runCatching { ApiStatMethod.valueOf(methodStr) }.getOrNull() ?: return@mapNotNull null
            ApiStatEntry(method = method, path = path, count = count)
        }
    }

    private fun updateExistingStats(
        existingMap: Map<Pair<ApiStatMethod?, String?>, ApiStat>,
        records: List<ApiStatEntry>
    ) {
        records.forEach { record ->
            val existing = existingMap[Pair(record.method, record.path)]
            if (existing != null) {
                existing.count = (existing.count ?: 0L) + record.count
            }
        }
    }

    private fun insertNewStats(
        statDate: LocalDate,
        existingKeys: Set<Pair<ApiStatMethod?, String?>>,
        records: List<ApiStatEntry>
    ) {
        val newStats = records
            .filter { Pair(it.method, it.path) !in existingKeys }
            .map { createApiStat(statDate, it) }

        if (newStats.isNotEmpty()) {
            apiStatRepository.saveAll(newStats)
        }
    }

    private fun createApiStat(statDate: LocalDate, entry: ApiStatEntry): ApiStat {
        return ApiStat(
            statDate = statDate,
            method = entry.method,
            path = entry.path,
            count = entry.count
        )
    }

    private fun normalizePath(path: String): String {
        if (path == "/") return path
        return path.removeSuffix("/")
    }

    private data class ApiStatEntry(
        val method: ApiStatMethod,
        val path: String,
        val count: Long
    )

}
