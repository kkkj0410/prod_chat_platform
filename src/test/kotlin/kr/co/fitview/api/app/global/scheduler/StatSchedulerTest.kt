package kr.co.fitview.api.app.global.scheduler

import kr.co.fitview.api.app.IntegrationTestSupport
import kr.co.fitview.api.app.domain.member.entity.Member
import kr.co.fitview.api.app.domain.member.repository.MemberRepository
import kr.co.fitview.api.app.domain.stat.entity.ActiveMemberStat
import kr.co.fitview.api.app.domain.stat.entity.ApiStat
import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.domain.stat.repository.ActiveMemberStatRepository
import kr.co.fitview.api.app.domain.stat.repository.ApiStatRepository
import kr.co.fitview.api.app.global.entity.Role
import kr.co.fitview.api.app.global.redis.enums.RedisKey
import kr.co.fitview.api.app.global.time.Time
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Test
import org.mockito.kotlin.any
import org.mockito.kotlin.given
import org.mockito.kotlin.never
import org.mockito.kotlin.then
import org.springframework.beans.factory.annotation.Autowired

class StatSchedulerTest @Autowired constructor(
    private val statScheduler: StatScheduler,
    private val memberRepository: MemberRepository,
    private val activeMemberStatRepository: ActiveMemberStatRepository,
    private val apiStatRepository: ApiStatRepository,
    private val time: Time,
) : IntegrationTestSupport() {

    @DisplayName("자정에 Redis에 저장된 전일 통계 데이터를 DB에 저장한다.")
    @Test
    fun syncDailyStatToDatabase() {
        // given
        val yesterday = time.nowLocalDate.minusDays(1)

        val member1 = Member(
            email = "user1@test.com",
            password = "password",
            role = Role.USER,
        )
        val member2 = Member(
            email = "user2@test.com",
            password = "password",
            role = Role.USER,
        )
        memberRepository.save(member1)
        memberRepository.save(member2)

        val member1LastActive = time.nowLocalDateTime.minusDays(1).withHour(15).withMinute(30).withSecond(0)
        val member2LastActive = time.nowLocalDateTime.minusDays(1).withHour(23).withMinute(50).withSecond(0)

        given(redisClient.hGetAll(RedisKey.ACTIVE_MEMBER.key(yesterday))).willReturn(
            mapOf(
                member1.id!!.toString() to member1LastActive.toString(),
                member2.id!!.toString() to member2LastActive.toString()
            )
        )

        given(redisClient.hGetAll(RedisKey.API_STAT.key(yesterday))).willReturn(
            mapOf(
                "GET:/api/v1/members/{id}" to "3",
                "POST:/api/v1/chats" to "7"
            )
        )

        // when
        statScheduler.syncDailyStatToDatabase()

        // then
        val activeStats = activeMemberStatRepository.findAll()
        assertThat(activeStats).hasSize(2)
        val activeStatMap = activeStats.associateBy { it.member!!.id }
        assertThat(activeStatMap[member1.id]!!.statDate).isEqualTo(yesterday)
        assertThat(activeStatMap[member1.id]!!.updatedAt).isEqualTo(member1LastActive)
        assertThat(activeStatMap[member2.id]!!.statDate).isEqualTo(yesterday)
        assertThat(activeStatMap[member2.id]!!.updatedAt).isEqualTo(member2LastActive)

        val apiStats = apiStatRepository.findAll()
        assertThat(apiStats).hasSize(2)
        val apiStatMap = apiStats.associateBy { Pair(it.method, it.path) }
        assertThat(apiStatMap[Pair(ApiStatMethod.GET, "/api/v1/members/{id}")]!!.count).isEqualTo(3L)
        assertThat(apiStatMap[Pair(ApiStatMethod.GET, "/api/v1/members/{id}")]!!.statDate).isEqualTo(yesterday)
        assertThat(apiStatMap[Pair(ApiStatMethod.POST, "/api/v1/chats")]!!.count).isEqualTo(7L)
        assertThat(apiStatMap[Pair(ApiStatMethod.POST, "/api/v1/chats")]!!.statDate).isEqualTo(yesterday)

        // TTL 방식으로 자동 만료되므로 redisClient.delete는 직접 호출되지 않아야 한다.
        then(redisClient).should(never()).delete(any())
    }

    @DisplayName("기존 DB에 통계가 이미 존재하는 경우에도 중복 생성하지 않고 최신값으로 갱신 및 합산한다.")
    @Test
    fun syncDailyStatToDatabaseWhenAlreadyExists() {
        // given
        val yesterday = time.nowLocalDate.minusDays(1)

        val member = Member(
            email = "user@test.com",
            password = "password",
            role = Role.USER,
        )
        memberRepository.save(member)

        val initialStat = ActiveMemberStat.of(
            member = member,
            statDate = yesterday
        )
        initialStat.updatedAt = time.nowLocalDateTime.minusDays(1).withHour(10).withMinute(0).withSecond(0)
        activeMemberStatRepository.save(initialStat)

        val existingApiStat = ApiStat.of(
            statDate = yesterday,
            method = ApiStatMethod.GET,
            path = "/api/v1/members/{id}"
        )
        existingApiStat.count = 5L
        apiStatRepository.save(existingApiStat)

        val latestActiveTime = time.nowLocalDateTime.minusDays(1).withHour(23).withMinute(59).withSecond(0)

        given(redisClient.hGetAll(RedisKey.ACTIVE_MEMBER.key(yesterday))).willReturn(
            mapOf(member.id!!.toString() to latestActiveTime.toString())
        )

        given(redisClient.hGetAll(RedisKey.API_STAT.key(yesterday))).willReturn(
            mapOf("GET:/api/v1/members/{id}" to "10")
        )

        // when
        statScheduler.syncDailyStatToDatabase()

        // then
        val activeStats = activeMemberStatRepository.findAll()
        assertThat(activeStats).hasSize(1)
        assertThat(activeStats[0].updatedAt).isEqualTo(latestActiveTime)

        val apiStats = apiStatRepository.findAll()
        assertThat(apiStats).hasSize(1)
        assertThat(apiStats[0].count).isEqualTo(15L)
    }

}
