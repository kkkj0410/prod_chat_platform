package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.IntegrationTestSupport
import kr.co.fitview.api.app.domain.stat.entity.ApiStat
import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.domain.stat.repository.ApiStatRepository
import kr.co.fitview.api.app.global.redis.enums.RedisKey
import kr.co.fitview.api.app.global.time.Time
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Test
import org.mockito.kotlin.given
import org.mockito.kotlin.then
import org.springframework.beans.factory.annotation.Autowired

class ApiStatServiceTest @Autowired constructor(
    private val apiStatService: ApiStatService,
    private val apiStatRepository: ApiStatRepository,
    private val time: Time
) : IntegrationTestSupport() {

    @DisplayName("api 호출 횟수를 Redis에 증가시킨다.")
    @Test
    fun increaseApiStat() {
        // when
        apiStatService.increaseApiStat(
            path = "/api/v1/members/{id}",
            method = ApiStatMethod.GET
        )

        // then
        then(redisClient).should().hIncrBy(
            key = RedisKey.API_STAT.key(time.nowLocalDate),
            hashKey = "GET:/api/v1/members/{id}",
            delta = 1L,
            ttlDays = 2L
        )
    }

    @DisplayName("api 호출 시 마지막 path에 /가 붙으면 제거하여 Redis에 증가시킨다.")
    @Test
    fun increaseApiStatDeleteSlash() {
        val slashPath = "/api/v1/members/{id}/"
        val notSlashPath = "/api/v1/members/{id}"

        // when
        apiStatService.increaseApiStat(
            path = slashPath,
            method = ApiStatMethod.GET
        )

        // then
        then(redisClient).should().hIncrBy(
            key = RedisKey.API_STAT.key(time.nowLocalDate),
            hashKey = "GET:$notSlashPath",
            delta = 1L,
            ttlDays = 2L
        )
    }

    @DisplayName("루트 경로(/)는 슬래시를 제거하지 않고 Redis에 증가시킨다.")
    @Test
    fun increaseApiStatRootPath() {
        // when
        apiStatService.increaseApiStat(
            path = "/",
            method = ApiStatMethod.GET
        )

        // then
        then(redisClient).should().hIncrBy(
            key = RedisKey.API_STAT.key(time.nowLocalDate),
            hashKey = "GET:/",
            delta = 1L,
            ttlDays = 2L
        )
    }

    @DisplayName("Redis에 저장된 API 통계를 DB에 새로 저장한다.")
    @Test
    fun saveAllFromRedis() {
        // given
        val statDate = time.nowLocalDate.minusDays(1)
        given(redisClient.hGetAll(RedisKey.API_STAT.key(statDate))).willReturn(
            mapOf("GET:/api/v1/members/{id}" to "5")
        )

        // when
        apiStatService.saveAllFromRedis(statDate)

        // then
        val apiStats = apiStatRepository.findAll()
        assertThat(apiStats).hasSize(1)
        assertThat(apiStats[0].statDate).isEqualTo(statDate)
        assertThat(apiStats[0].method).isEqualTo(ApiStatMethod.GET)
        assertThat(apiStats[0].path).isEqualTo("/api/v1/members/{id}")
        assertThat(apiStats[0].count).isEqualTo(5L)
    }

    @DisplayName("이미 DB에 통계가 있는 경우 Redis에 있는 값으로 count를 갱신한다.")
    @Test
    fun saveAllFromRedisUpdateCount() {
        // given
        val statDate = time.nowLocalDate.minusDays(1)
        val existingApiStat = ApiStat.of(
            statDate = statDate,
            method = ApiStatMethod.GET,
            path = "/api/v1/members/{id}"
        )
        existingApiStat.count = 10L
        apiStatRepository.save(existingApiStat)

        given(redisClient.hGetAll(RedisKey.API_STAT.key(statDate))).willReturn(
            mapOf("GET:/api/v1/members/{id}" to "5")
        )

        // when
        apiStatService.saveAllFromRedis(statDate)

        // then
        val apiStats = apiStatRepository.findAll()
        assertThat(apiStats).hasSize(1)
        assertThat(apiStats[0].count).isEqualTo(5L)
    }

    @DisplayName("조회되지 않는 HTTP 메서드에 대해서는 DB 저장을 생략한다.")
    @Test
    fun saveAllFromRedisSkipInvalidMethod() {
        // given
        val statDate = time.nowLocalDate.minusDays(1)
        given(redisClient.hGetAll(RedisKey.API_STAT.key(statDate))).willReturn(
            mapOf(
                "UNKNOWN:/api/v1/invalid" to "5",
                "GET:/api/v1/valid" to "3"
            )
        )

        // when
        apiStatService.saveAllFromRedis(statDate)

        // then
        val apiStats = apiStatRepository.findAll()
        assertThat(apiStats).hasSize(1)
        assertThat(apiStats[0].method).isEqualTo(ApiStatMethod.GET)
        assertThat(apiStats[0].path).isEqualTo("/api/v1/valid")
        assertThat(apiStats[0].count).isEqualTo(3L)
    }

}
