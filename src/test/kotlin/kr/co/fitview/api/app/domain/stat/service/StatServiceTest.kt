package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.IntegrationTestSupport
import kr.co.fitview.api.app.domain.member.entity.Member
import kr.co.fitview.api.app.domain.member.repository.MemberRepository
import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.domain.stat.repository.ActiveMemberStatRepository
import kr.co.fitview.api.app.domain.stat.repository.ApiStatRepository
import kr.co.fitview.api.app.global.entity.Role
import kr.co.fitview.api.app.global.security.UserPrincipal
import kr.co.fitview.api.app.global.time.Time
import kr.co.fitview.api.app.global.util.SecurityUtil
import org.assertj.core.api.Assertions.assertThat
import org.assertj.core.api.Assertions.tuple
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Test
import org.mockito.kotlin.given
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.test.context.bean.override.mockito.MockitoBean

class StatServiceTest @Autowired constructor(
    private val statService: StatService,
    private val memberRepository: MemberRepository,
    private val apiStatRepository: ApiStatRepository,
    private val activeMemberStatRepository: ActiveMemberStatRepository,
    private val activeMemberStatQueryService: ActiveMemberStatQueryService,
    private val time: Time
) : IntegrationTestSupport() {

    @AfterEach
    fun tearDown() {
        SecurityContextHolder.clearContext()
    }

    private fun setMemberFromSecurity(memberId: Long) {
        val userPrincipal = UserPrincipal(memberId, Role.USER)
        val authentication = UsernamePasswordAuthenticationToken(userPrincipal, null, userPrincipal.authorities)
        SecurityContextHolder.getContext().authentication = authentication
    }

    private fun createMember(): Member =
        memberRepository.save(
            Member(
                email = "email",
                password = "password",
                role = Role.USER,
            )
        )

    @DisplayName("로그인한 회원의 요청이면 활성 회원 통계와 API 통계를 모두 기록한다.")
    @Test
    fun recordWithLoginMember() {
        // given
        val member = createMember()
        setMemberFromSecurity(member.id!!)

        // when
        statService.record("/api/v1/members/me", "GET")

        // then
        val activeMemberStat = activeMemberStatQueryService.findActiveMemberStatFrom(
            statDate = time.nowLocalDate,
            memberId = member.id!!
        )
        assertThat(activeMemberStat).isNotNull

        assertThat(apiStatRepository.findAll())
            .hasSize(1)
            .extracting("path", "method")
            .containsExactly(tuple("/api/v1/members/me", ApiStatMethod.GET))
    }

    @DisplayName("비로그인 요청이면 활성 회원 통계는 기록하지 않고 API 통계만 기록한다.")
    @Test
    fun recordWithoutLoginMember() {
        // when
        statService.record("/api/v1/products", "GET")

        // then
        assertThat(activeMemberStatRepository.findAll()).isEmpty()

        assertThat(apiStatRepository.findAll())
            .hasSize(1)
            .extracting("path", "method")
            .containsExactly(tuple("/api/v1/products", ApiStatMethod.GET))
    }

    @DisplayName("HTTP 메서드가 소문자여도 대문자로 변환해 API 통계를 기록한다.")
    @Test
    fun recordWithLowercaseMethod() {
        // when
        statService.record("/api/v1/products", "get")

        // then
        assertThat(apiStatRepository.findAll())
            .hasSize(1)
            .extracting("path", "method")
            .containsExactly(tuple("/api/v1/products", ApiStatMethod.GET))
    }

    @DisplayName("지원하지 않는 HTTP 메서드면 API 통계는 기록하지 않고 활성 회원 통계만 기록한다.")
    @Test
    fun notRecordApiStatWithUnsupportedMethod() {
        // given
        val member = createMember()
        setMemberFromSecurity(member.id!!)

        // when
        statService.record("/api/v1/products", "INVALID")

        // then
        assertThat(activeMemberStatRepository.findAll()).hasSize(1)
        assertThat(apiStatRepository.findAll()).isEmpty()
    }
}