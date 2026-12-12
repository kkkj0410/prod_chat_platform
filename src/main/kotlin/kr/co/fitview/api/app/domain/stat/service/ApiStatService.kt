package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.domain.stat.entity.ApiStat
import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.domain.stat.repository.ApiStatRepository
import kr.co.fitview.api.app.global.redis.service.RedisService
import kr.co.fitview.api.app.global.time.Time
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Propagation
import org.springframework.transaction.annotation.Transactional
import java.time.LocalDate

@Service
@Transactional
class ApiStatService(
    private val apiStatRepository: ApiStatRepository,
    private val redisService: RedisService,
    private val time: Time
) {

    @Transactional(propagation = Propagation.NOT_SUPPORTED)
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

    fun saveAllFromRedis(statDate: LocalDate) {
        val cacheApiStatsMap = redisService.getApiStats(statDate)
        if (cacheApiStatsMap.isEmpty()) return

        val existingStats = apiStatRepository.findAllByStatDate(statDate)
        val existingMap = existingStats.associateBy { Pair(it.method!!, it.path!!) }

        val cacheApiStats = parseCacheApiStats(statDate, cacheApiStatsMap)
        updateExistingStats(existingMap, cacheApiStats)
        insertNewStats(existingMap.keys, cacheApiStats)
    }

    private fun parseCacheApiStats(statDate: LocalDate, cacheApiStatsMap: Map<String, Long>): List<ApiStat> {
        return cacheApiStatsMap.mapNotNull { (field, count) ->
            val methodStr = field.substringBefore(":")
            val path = field.substringAfter(":")
            val method = runCatching { ApiStatMethod.valueOf(methodStr) }.getOrNull() ?: return@mapNotNull null
            ApiStat(
                statDate = statDate,
                method = method,
                path = path,
                count = count
            )
        }
    }

    private fun updateExistingStats(
        existingMap: Map<Pair<ApiStatMethod, String>, ApiStat>,
        redisStats: List<ApiStat>
    ) {
        redisStats.forEach { stat ->
            val existing = existingMap[Pair(stat.method, stat.path)]
            if (existing != null) {
                existing.count = stat.count
            }
        }
    }

    private fun insertNewStats(
        existingKeys: Set<Pair<ApiStatMethod?, String?>>,
        redisStats: List<ApiStat>
    ) {
        val newStats = redisStats.filter { Pair(it.method, it.path) !in existingKeys }
        if (newStats.isNotEmpty()) {
            apiStatRepository.saveAll(newStats)
        }
    }

    private fun normalizePath(path: String): String {
        if (path == "/") return path
        return path.removeSuffix("/")
    }

}
