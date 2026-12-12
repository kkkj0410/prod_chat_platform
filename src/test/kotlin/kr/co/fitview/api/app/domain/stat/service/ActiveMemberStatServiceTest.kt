package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.IntegrationTestSupport
import kr.co.fitview.api.app.domain.member.entity.Member
import kr.co.fitview.api.app.domain.member.repository.MemberRepository
import kr.co.fitview.api.app.domain.stat.entity.ActiveMemberStat
import kr.co.fitview.api.app.domain.stat.repository.ActiveMemberStatRepository
import kr.co.fitview.api.app.global.entity.Role
import kr.co.fitview.api.app.global.redis.enums.RedisKey
import kr.co.fitview.api.app.global.time.Time
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Test
import org.mockito.kotlin.given
import org.mockito.kotlin.then
import org.springframework.beans.factory.annotation.Autowired

class ActiveMemberStatServiceTest @Autowired constructor(
    private val memberRepository: MemberRepository,
    private val activeMemberStatRepository: ActiveMemberStatRepository,
    private val activeMemberStatService: ActiveMemberStatService,
    private val time: Time
) : IntegrationTestSupport() {

    @DisplayName("회원 사용 기록을 Redis에 저장한다.")
    @Test
    fun saveActiveMemberStat() {
        // given
        val member = Member(
            email = "email",
            password = "password",
            role = Role.USER,
        )
        memberRepository.save(member)

        val statDate = time.nowLocalDate
        val now = time.nowLocalDateTime

        // when
        activeMemberStatService.saveActiveMemberStat(
            memberId = member.id!!
        )

        // then
        then(redisClient).should().hSet(
            key = RedisKey.ACTIVE_MEMBER.key(statDate),
            hashKey = member.id!!.toString(),
            value = now.toString(),
            ttlDays = 2L
        )
    }

    @DisplayName("Redis에 저장된 회원 사용 기록을 DB에 저장한다.")
    @Test
    fun saveAllFromRedis() {
        // given
        val member = Member(
            email = "email",
            password = "password",
            role = Role.USER,
        )
        memberRepository.save(member)

        val statDate = time.nowLocalDate.minusDays(1)
        val lastActiveAt = time.nowLocalDateTime.minusDays(1).withHour(23).withMinute(59).withSecond(0)

        given(redisClient.hGetAll(RedisKey.ACTIVE_MEMBER.key(statDate))).willReturn(
            mapOf(member.id!!.toString() to lastActiveAt.toString())
        )

        // when
        activeMemberStatService.saveAllFromRedis(statDate)

        // then
        val findActiveMemberStats = activeMemberStatRepository.findAll()
        assertThat(findActiveMemberStats).hasSize(1)
        assertThat(findActiveMemberStats[0].member!!.id!!).isEqualTo(member.id!!)
        assertThat(findActiveMemberStats[0].statDate).isEqualTo(statDate)
        assertThat(findActiveMemberStats[0].updatedAt).isEqualTo(lastActiveAt)
    }

    @DisplayName("이미 DB에 당일 활성 기록이 있는 경우 마지막 요청 시간으로 updatedAt을 갱신한다.")
    @Test
    fun saveAllFromRedisUpdateLatestTime() {
        // given
        val member = Member(
            email = "email",
            password = "password",
            role = Role.USER,
        )
        memberRepository.save(member)

        val statDate = time.nowLocalDate.minusDays(1)
        val initialStat = ActiveMemberStat.of(
            member = member,
            statDate = statDate
        )
        initialStat.updatedAt = time.nowLocalDateTime.minusDays(1).withHour(10).withMinute(0).withSecond(0)
        activeMemberStatRepository.save(initialStat)

        val latestActiveAt = time.nowLocalDateTime.minusDays(1).withHour(23).withMinute(59).withSecond(0)

        given(redisClient.hGetAll(RedisKey.ACTIVE_MEMBER.key(statDate))).willReturn(
            mapOf(member.id!!.toString() to latestActiveAt.toString())
        )

        // when
        activeMemberStatService.saveAllFromRedis(statDate)

        // then
        val findActiveMemberStats = activeMemberStatRepository.findAll()
        assertThat(findActiveMemberStats).hasSize(1)
        assertThat(findActiveMemberStats[0].id!!).isEqualTo(initialStat.id!!)
        assertThat(findActiveMemberStats[0].updatedAt).isEqualTo(latestActiveAt)
    }

    @DisplayName("Redis에 회원 사용 기록이 없으면 DB에 아무 작업도 수행하지 않는다.")
    @Test
    fun saveAllFromRedisEmpty() {
        // given
        val statDate = time.nowLocalDate.minusDays(1)
        given(redisClient.hGetAll(RedisKey.ACTIVE_MEMBER.key(statDate))).willReturn(emptyMap())

        // when
        activeMemberStatService.saveAllFromRedis(statDate)

        // then
        val findActiveMemberStats = activeMemberStatRepository.findAll()
        assertThat(findActiveMemberStats).isEmpty()
    }

}
