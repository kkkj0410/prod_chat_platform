package kr.co.fitview.api.app.domain.member.controller

import com.fasterxml.jackson.databind.ObjectMapper
import jakarta.validation.Valid
import kr.co.fitview.api.app.domain.address.dto.response.AddressResponse
import kr.co.fitview.api.app.domain.address.service.AddressQueryService
import kr.co.fitview.api.app.domain.app_feedback.service.AppFeedbackQueryService
import kr.co.fitview.api.app.domain.app_feedback.service.RecommendationAppFeedbackDismissLogService
import kr.co.fitview.api.app.domain.member.condition.MemberLocalCondition
import kr.co.fitview.api.app.domain.member.condition.MemberReviewCondition
import kr.co.fitview.api.app.domain.member.dto.request.MemberReserveNicknameRequest
import kr.co.fitview.api.app.domain.member.dto.request.MemberUpdateRequest
import kr.co.fitview.api.app.domain.member.dto.request.MemberWithdrawRequest
import kr.co.fitview.api.app.domain.member.dto.response.*
import kr.co.fitview.api.app.domain.member.service.MemberQueryService
import kr.co.fitview.api.app.domain.member.service.MemberService
import kr.co.fitview.api.app.domain.member.service.MemberWithdrawReasonQueryService
import kr.co.fitview.api.app.domain.member.service.MemberWithdrawReasonService
import kr.co.fitview.api.app.domain.review.dto.response.ReviewResponse
import kr.co.fitview.api.app.domain.review.dto.response.ReviewTagCountResponse
import kr.co.fitview.api.app.domain.review.service.ReviewQueryService
import kr.co.fitview.api.app.domain.review.service.ReviewTagCountQueryService
import kr.co.fitview.api.app.global.dto.ApiResponse
import kr.co.fitview.api.app.global.dto.SuccessCursorAtPagedResponse
import kr.co.fitview.api.app.global.dto.SuccessPagedResponse
import kr.co.fitview.api.app.global.util.SecurityUtil
import org.slf4j.LoggerFactory
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.*


@RestController
@RequestMapping("/api/v1/members")
class MemberController(
    val memberService : MemberService,
    val memberQueryService : MemberQueryService,
    val memberWithdrawReasonService : MemberWithdrawReasonService,
    val memberWithdrawReasonQueryService : MemberWithdrawReasonQueryService,
    val addressQueryService : AddressQueryService,
    val reviewTagCountQueryService: ReviewTagCountQueryService,
    val reviewQueryService: ReviewQueryService,
    val appFeedbackQueryService : AppFeedbackQueryService,
    val recommendationAppFeedbackDismissLogService : RecommendationAppFeedbackDismissLogService,
    val securityUtil : SecurityUtil,
    val objectMapper : ObjectMapper,
) {

    private val log = LoggerFactory.getLogger(this.javaClass)

    @GetMapping("/me")
    fun memberMe() : ResponseEntity<ApiResponse<MemberProfileResponse>> {
        val response = memberQueryService.findMemberProfile(securityUtil.getMemberId())

        return ResponseEntity.ok(ApiResponse.success(response))
    }

    @DeleteMapping("/me")
    fun memberRemove() : ResponseEntity<ApiResponse<*>> {
        memberService.removeMember(securityUtil.getMemberId())
        return ResponseEntity.ok(ApiResponse.success("ok"))
    }

    @PatchMapping("/me")
    fun memberModify(
        @Valid
        @RequestBody
        request : MemberUpdateRequest
    ) : ResponseEntity<ApiResponse<*>> {

        memberService.modifyMember(securityUtil.getMemberId(), request.toServiceRequest())

        return ResponseEntity.ok(ApiResponse.success("ok"))
    }

    @GetMapping("/addresses")
    fun memberAddressDetails(
    ) : ResponseEntity<ApiResponse<AddressResponse>> {

        val response = addressQueryService.findAddressFromMemberId(securityUtil.getMemberId())

        return ResponseEntity.ok(ApiResponse.success(response))
    }

    @GetMapping("/recommendations")
    fun memberRecommendationList(
        @RequestParam(name = "size", defaultValue = "10") size: Int
    ) : ResponseEntity<MemberRecommendationWithMetaResponse> {

        val data = memberQueryService.findRandomMemberWithinRecommendation(securityUtil.getMemberId(), size)
        val appFeedback = appFeedbackQueryService.findActiveAppFeedbackCard(securityUtil.getMemberId())

        val response = MemberRecommendationWithMetaResponse.of(
            data = data,
            appFeedback = appFeedback
        )

        return ResponseEntity.ok(response)
    }


    @GetMapping("/local/{seed}")
    fun memberLocalList(
        @ModelAttribute
        condition : MemberLocalCondition,

        @PathVariable
        seed : Long

        ) : ResponseEntity<ApiResponse<SuccessPagedResponse<MemberLocalResponse>>> {

        log.info(
            "api_query_usage {}",
            objectMapper.writeValueAsString(
                mapOf(
                    "endpoint" to "/api/v1/members/local/{seed}",
                    "memberId" to securityUtil.getMemberId(),
                    "seed" to seed,
                    "condition" to condition
                )
            )
        )

        val memberSlice = memberQueryService.findRandomMemberWithinLocal(
            memberId = securityUtil.getMemberId(),
            condition = condition,
            seed = seed,
            maxSize = 300
        )

        val response = ApiResponse.successWithPagination(memberSlice)

        // 전체 개수는 세지 않는다. 앱이 받는 응답 구조를 유지하려고 0을 넣으며, 다음 페이지가 있는지는 hasNext로 판단한다
        val pagination = response.data.pagination.copy(totalElements = 0, totalPages = 0)

        return ResponseEntity.ok(response.copy(data = response.data.copy(pagination = pagination)))
    }

    @GetMapping("/{memberId}")
    fun memberDetails(
        @PathVariable
        memberId : Long
    ): ResponseEntity<ApiResponse<MemberDetailResponse>> {
        val response = memberQueryService.findMemberDetail(securityUtil.getMemberId(), memberId)

        return ResponseEntity.ok(ApiResponse.success(response))
    }

    @GetMapping("/{memberId}/reviews/tags")
    fun memberReviewTagList(
        @PathVariable
        memberId : Long
    ): ResponseEntity<ApiResponse<List<ReviewTagCountResponse>>> {

        val response = reviewTagCountQueryService.findAllReviewTagCountFrom(memberId)

        return ResponseEntity.ok(ApiResponse.success(response))
    }

    @GetMapping("/{memberId}/reviews")
    fun memberReviewList(
        @PathVariable
        memberId : Long,

        @ModelAttribute
        condition : MemberReviewCondition,

        ): ResponseEntity<ApiResponse<SuccessCursorAtPagedResponse<ReviewResponse>>> {

        val response = reviewQueryService.findReviewFromCondition(memberId, condition)

        return ResponseEntity.ok(ApiResponse.successWithCursorAtPagination(
            slice = response,
            timeExtractor = { it.postedAt }
        ))
    }

    @PostMapping("/withdraw")
    fun memberWithdraw(
        @Valid
        @RequestBody
        request : MemberWithdrawRequest
    ): ResponseEntity<ApiResponse<String>> {

        memberWithdrawReasonService.deleteMember(securityUtil.getMemberId(), request.toServiceRequest())

        return ResponseEntity.ok(ApiResponse.success("ok"))
    }

    @GetMapping("/withdraw")
    fun memberWithdrawList(
    ): ResponseEntity<ApiResponse<List<MemberWithdrawResponse>>> {

        val response = memberWithdrawReasonQueryService.findAllMemberWithdrawReason()

        return ResponseEntity.ok(ApiResponse.success(response))
    }


    @PostMapping("/recommendations/app-feedbacks/dismiss")
    fun recommendationsAppFeedbackDismiss(
    ): ResponseEntity<ApiResponse<String>> {

        recommendationAppFeedbackDismissLogService.addDismissLog(securityUtil.getMemberId())

        return ResponseEntity.ok(ApiResponse.success("ok"))
    }

    @PostMapping("/nicknames/reserve")
    fun memberReserveNickname(
        @Valid
        @RequestBody
        request : MemberReserveNicknameRequest
    ): ResponseEntity<ApiResponse<MemberReserveNicknameResponse>> {

        val response = memberService.reserveNickname(
            memberId = securityUtil.getMemberId(),
            request = request.toServiceRequest()
        )

        return ResponseEntity.ok(ApiResponse.success(response))
    }

}
