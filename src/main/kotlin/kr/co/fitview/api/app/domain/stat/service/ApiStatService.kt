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

        val newStats = mutableListOf<ApiStat>()

        apiStatsMap.forEach { (field, count) ->
            val methodStr = field.substringBefore(":")
            val path = field.substringAfter(":")
            val method = runCatching { ApiStatMethod.valueOf(methodStr) }.getOrNull() ?: return@forEach

            val existing = existingMap[Pair(method, path)]
            if (existing != null) {
                existing.count = (existing.count ?: 0L) + count
            } else {
                newStats.add(
                    ApiStat(
                        statDate = statDate,
                        method = method,
                        path = path,
                        count = count
                    )
                )
            }
        }

        if (newStats.isNotEmpty()) {
            apiStatRepository.saveAll(newStats)
        }
    }

    private fun normalizePath(path: String): String {
        if (path == "/") return path
        return path.removeSuffix("/")
    }

}
