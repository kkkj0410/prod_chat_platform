package kr.co.fitview.api.app.domain.member.service

import kr.co.fitview.api.app.domain.address.constant.AddressConstant
import kr.co.fitview.api.app.domain.address.entity.Address
import kr.co.fitview.api.app.domain.address.entity.enums.AddressSiDo
import kr.co.fitview.api.app.domain.address.service.AddressQueryService
import kr.co.fitview.api.app.domain.chat.service.ChatRoomQueryService
import kr.co.fitview.api.app.domain.favorite.service.FavoriteQueryService
import kr.co.fitview.api.app.domain.member.condition.AdminMemberCondition
import kr.co.fitview.api.app.domain.member.condition.MemberLocalCondition
import kr.co.fitview.api.app.domain.member.dto.BoundingBox
import kr.co.fitview.api.app.domain.member.dto.response.*
import kr.co.fitview.api.app.domain.member.entity.Member
import kr.co.fitview.api.app.domain.member.entity.WorkoutTime
import kr.co.fitview.api.app.domain.member.entity.enums.WorkoutTimeName
import kr.co.fitview.api.app.domain.member.repository.MemberRepository
import kr.co.fitview.api.app.domain.workout_partner.entity.enums.WorkoutPartnerRequestStatus
import kr.co.fitview.api.app.domain.workout_partner.service.WorkoutPartnerQueryService
import kr.co.fitview.api.app.domain.workout_partner.service.WorkoutPartnerRequestQueryService
import kr.co.fitview.api.app.global.exception.GlobalException
import kr.co.fitview.api.app.global.exception.error.global.GlobalErrorCode
import kr.co.fitview.api.app.global.exception.error.member.MemberErrorCode
import kr.co.fitview.api.app.global.random.RandomCustom
import kr.co.fitview.api.app.global.redis.service.RedisService
import org.springframework.data.domain.PageRequest
import org.springframework.data.domain.Slice
import org.springframework.data.domain.SliceImpl
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import org.springframework.util.DigestUtils
import java.time.LocalDate
import java.time.LocalTime
import kotlin.math.cos


@Service
@Transactional(readOnly = true)
class MemberQueryService(
    private val memberRepository : MemberRepository,
    private val workoutPartnerQueryService : WorkoutPartnerQueryService,
    private val workoutPartnerRequestQueryService : WorkoutPartnerRequestQueryService,
    private val chatRoomQueryService : ChatRoomQueryService,
    private val addressQueryService : AddressQueryService,
    private val redisService : RedisService,
    private val favoriteQueryService : FavoriteQueryService,
    private val randomCustom : RandomCustom
) {

    fun findMemberWorkoutRequestProfileFrom(memberId : Long) : MemberWorkoutPartnerProfileResponse? {
        return memberRepository.findMemberWorkoutRequestProfile(memberId)
    }


    fun findMemberFromId(memberId : Long) : Member?{
        return memberRepository.findByIdAndDeletedAtIsNull(memberId)
    }

    fun findMemberFromIdAndSignup(memberId : Long) : Member?{
        return memberRepository.findByIdAndSignupAtIsNotNullAndDeletedAtIsNull(memberId)
    }

    fun findChatMemberFromOrElseThrow(memberId : Long, chatRoomId: Long): ChatMemberProfileResponse {
        val response = memberRepository.findMemberByPrivateChatRoomId(memberId, chatRoomId)
            ?: throw GlobalException(MemberErrorCode.MEMBER_NOT_FOUND)

        return response
    }

    fun findMemberChatProfileFrom(memberId: Long): MemberChatProfileResponse? {
        return memberRepository.findMemberChatProfileByDeletedAtIsNull(memberId)
    }

    fun findMemberReferenceFrom(memberId : Long)  : Member {
        return memberRepository.getReferenceById(memberId)
    }

    fun findAllMemberProfileFrom(chatRoomIds : List<Long>) : List<ChatRoomMemberProfile>{
        return memberRepository.findAllChatRoomMemberProfile(chatRoomIds)
    }

    fun findAllMemberProfileFrom(chatRoomId : Long) : List<ChatRoomMemberProfile>{
        return memberRepository.findAllChatRoomMemberProfile(chatRoomId)
    }

    fun findMemberProfileFrom(memberId : Long, chatRoomId : Long) : ChatRoomMemberProfile? {
        return memberRepository.findChatRoomMemberProfile(memberId, chatRoomId)
    }

    fun findMemberProfileFromMemberId(memberId : Long) : MemberProfile? {
        return memberRepository.findMemberProfileBy(memberId)
    }

    fun findMemberProfileFromMemberId(memberOneId : Long, memberTwoId : Long) : MemberProfiles? {
        return memberRepository.findMemberProfileBy(memberOneId, memberTwoId)
    }

    fun findMemberFromEmail(email : String) : Member?{
        return memberRepository.findByEmailAndDeletedAtIsNull(email)
    }

    fun findMemberFromProviderId(providerId : String) : Member?{
        return memberRepository.findByProviderIdAndDeletedAtIsNull(providerId)
    }

    fun findMemberOrElseThrow(memberId: Long) : Member {
        return findMemberFromId(memberId)
            ?: throw GlobalException(MemberErrorCode.MEMBER_NOT_FOUND)
    }

    fun findMemberProfile(memberId: Long) : MemberProfileResponse{
        val response = memberRepository.findMemberProfileByDeletedAtIsNull(memberId)
            ?: throw GlobalException(GlobalErrorCode.ENTITY_NOT_FOUND)

        return response
    }

    fun findMemberDetail(fromMemberId : Long, toMemberId : Long) : MemberDetailResponse{
        val findProfile = findMemberProfile(toMemberId)
        val otherProfile = OtherMemberProfileResponse.fromMemberProfile(findProfile)

        val findWorkoutPartnerStatus : WorkoutPartnerStatusResponse = workoutPartnerQueryService.findWorkoutPartnerStatus(fromMemberId, toMemberId)

        val isFavorite = favoriteQueryService.findFavoriteFrom(
            fromMemberId = fromMemberId,
            toMemberId = toMemberId
        ) != null

        return MemberDetailResponse(
            profile = otherProfile,
            workoutPartner = findWorkoutPartnerStatus,
            isFavorite = isFavorite
        )
    }

    fun findRandomMemberWithinLocal(
        memberId: Long,
        condition: MemberLocalCondition,
        seed: Long,
        maxSize : Int
    ): Slice<MemberLocalResponse> {

        val randomMemberId: Long = createRandomMemberId(memberId, seed)

        val findAddress = addressQueryService.findAddressEntityFrom(memberId)
        val boundingBox = createBoundingBox(findAddress!!, condition.radiusKm)

        val page = condition.page.coerceAtLeast(1)
        val searchKey = createLocalSearchKey(randomMemberId, boundingBox, condition)
        val previousMemberIds = findPreviousLocalMemberIds(memberId, seed, searchKey, page, condition.size, maxSize)

        // 요청한 페이지까지만 조회한다. 항상 같은 시작점부터 회원 ID순으로 읽으므로 페이지끼리 겹치지 않는다
        // 다음 페이지가 있는지 확인하려고 1명 더 조회한다. 단, 최대 인원(maxSize)을 넘기지 않는다
        val requestedSize = page.toLong() * condition.size
        val fetchSize = (requestedSize + 1)
            .coerceAtMost(maxSize.toLong())
            .toInt() - previousMemberIds.size

        val findMembers = memberRepository.findMemberWithinLocal(
            memberId = memberId,
            randomMemberId = randomMemberId,
            boundingBox = boundingBox,
            condition = condition,
            maxSize = fetchSize,
            lastMemberId = previousMemberIds.lastOrNull()
        )
        val members = findMembers.toMutableList()
        val localMemberIds = previousMemberIds + findMembers.map{it.memberId}

        if(findMembers.size < fetchSize){
            val remainSize = fetchSize - findMembers.size

            val findSeoulMembers = memberRepository.findMemberWithinSeoulByNotMemberIds(
                meMemberId = memberId,
                size = remainSize,
                memberIds = localMemberIds
            )

            members.addAll(findSeoulMembers)
        }

        val hasNext = previousMemberIds.size + members.size > requestedSize

        if (hasNext) {
            saveNextLocalCursor(memberId, seed, searchKey, page + 1, localMemberIds, requestedSize.toInt(), randomMemberId)
        }

        val memberPage = createProfilePage(condition, members, previousMemberIds.size, localMemberIds.toSet(), seed, hasNext)
        val otherMemberIds = memberPage.content.map { it.memberId }

        val findWorkoutPartnerRequests = workoutPartnerRequestQueryService.findActiveRequests(
            meMemberId = memberId,
            otherMemberIds = otherMemberIds
        )

        val requestMap = findWorkoutPartnerRequests.associateBy { request ->
            if (request.getFromMemberId() == memberId) request.getToMemberId() else request.getFromMemberId()
        }

        // 채팅방 ID는 요청이 수락된 상대에게만 응답하므로 그 상대만 조회한다. 없으면 쿼리를 실행하지 않는다
        val acceptedMemberIds = requestMap
            .filterValues { it.status == WorkoutPartnerRequestStatus.ACCEPT }
            .keys
            .toList()

        val findChatRooms = chatRoomQueryService.findChatRoomFrom(memberId, acceptedMemberIds)

        val chatRoomMap = findChatRooms.associate {
            it.otherMemberId to it.chatRoomId
        }

        return memberPage.map { member ->

            val request = requestMap[member.memberId]

            val lastWorkoutPartnerRequest = request?.let { req ->

                val chatRoomId = if (req.status == WorkoutPartnerRequestStatus.ACCEPT) {
                    chatRoomMap[member.memberId]
                } else {
                    null
                }

                LastWorkoutPartnerRequestResponse(
                    workoutPartnerRequestId = req.id!!,
                    status = req.status!!,
//                    isSentByMe = req.getFromMemberId() == memberId,
                    chatRoomId = chatRoomId
                )
            }

            member.copy(lastWorkoutPartnerRequest = lastWorkoutPartnerRequest)
        }
    }


    fun findRandomMemberWithinRecommendation(
        memberId: Long,
        size : Int,
        seed: Long = System.currentTimeMillis()
    ) : List<MemberRecommendationResponse>{

        val findMeMember = findMemberOrElseThrow(memberId)

        val findMemberMaxId = memberRepository.findMemberMaxId()
            ?: throw GlobalException(GlobalErrorCode.ENTITY_NOT_FOUND)

        val randomMemberId = randomCustom.nextLong(seed, 1, findMemberMaxId + 1)

        val findMemberByRecommendations = memberRepository.findMemberWithinRecommendation(findMeMember, randomMemberId, size)

        val response : List<MemberRecommendationResponse>

        if(findMemberByRecommendations.size >= size){
            response = randomCustom.shuffled(seed, findMemberByRecommendations)
        }
        else{
            val remain = size - findMemberByRecommendations.size
            val memberIds = findMemberByRecommendations.map{it.memberId}

            val findMemberInSeoul = memberRepository.findMemberByNotMemberIdsWithinRecommendationsAndSeoul(
                memberId = memberId,
                memberIds = memberIds,
                size = remain
            )

            response = randomCustom.shuffled(seed, findMemberByRecommendations) + randomCustom.shuffled(seed, findMemberInSeoul)
        }

        val otherMemberIds = response.map { it.memberId }

        val findWorkoutPartnerRequests = workoutPartnerRequestQueryService.findActiveRequests(
            meMemberId = memberId,
            otherMemberIds = otherMemberIds
        )

        val findChatRooms = chatRoomQueryService.findChatRoomFrom(memberId, otherMemberIds)

        val requestMap = findWorkoutPartnerRequests.associateBy { request ->
            if (request.getFromMemberId() == memberId) request.getToMemberId() else request.getFromMemberId()
        }

        val chatRoomMap = findChatRooms.associate {
            it.otherMemberId to it.chatRoomId
        }

        return response.map { member ->

            val request = requestMap[member.memberId]

            val lastWorkoutPartnerRequest = request?.let { req ->

                val chatRoomId = if (req.status == WorkoutPartnerRequestStatus.ACCEPT) {
                    chatRoomMap[member.memberId]
                } else {
                    null
                }

                LastWorkoutPartnerRequestResponse(
                    workoutPartnerRequestId = req.id!!,
                    status = req.status!!,
//                    isSentByMe = req.getFromMemberId() == memberId,
                    chatRoomId = chatRoomId
                )
            }

            member.copy(lastWorkoutPartnerRequest = lastWorkoutPartnerRequest)
        }

    }

    fun findOtherMemberFrom(memberId : Long, chatRoomId : Long) : Member? {
        return memberRepository.findOtherMemberBy(memberId, chatRoomId)
    }

    fun findAllMemberFrom(condition: AdminMemberCondition) : Slice<AdminMemberResponse> {
       return memberRepository.findAllMemberBy(condition)
    }

    fun findDeletedMemberFrom(memberId : Long) : Member?{
        return memberRepository.findByIdAndDeletedAtIsNotNull(memberId)
    }

    fun countMemberFromCreatedAtDate(date : LocalDate) : Int{
        return memberRepository.countMemberByCreatedAtDate(date)
    }

    fun countNotSignupMemberFromCreatedAtDate(date : LocalDate) : Int{
        return memberRepository.countNotSignupMemberByCreatedAtDate(date)
    }

    fun existsMemberNickname(nickname: String) : Boolean {
        return memberRepository.existsByNicknameAndDeletedAtIsNull(nickname)
    }

    fun findSignupMemberIdsFrom(signupDate: LocalDate): List<Long> {
        return memberRepository.findMemberIdsBySignupAtBetween(
            start = signupDate.atStartOfDay(),
            end = signupDate.atTime(LocalTime.MAX)
        )
    }

    private fun validateDuplicatedEmail(member: Member) {
        findMemberFromEmail(member.email!!)?.let {
            throw GlobalException(MemberErrorCode.MEMBER_DUPLICATE_EMAIL)
        }
    }

    private fun validateDuplicatedProviderId(member: Member) {
        findMemberFromProviderId(member.providerId!!)?.let {
            throw GlobalException(MemberErrorCode.MEMBER_DUPLICATE_PROVIDER)
        }
    }


    private fun createNewWorkoutTimes(
        workoutTimeNames: List<WorkoutTimeName>,
        member: Member
    ) = workoutTimeNames
        .map { WorkoutTime(member = member, name = it) }

    private fun createBoundingBox(address: Address, radiusKm : Int) : BoundingBox {
        var lat = address.lat
        var lng = address.lng

        if(address.siDo != AddressSiDo.SEOUL){
            lat = AddressConstant.DEFAULT_LAT
            lng = AddressConstant.DEFAULT_LNG
        }

        val latDeg = radiusKm.toDouble().div(111)
        val latRad = Math.toRadians(address.lat!!)
        val lngDeg = radiusKm.toDouble().div(111 * cos(latRad))

        val minLat = lat?.minus(latDeg)
        val maxLat = lat?.plus(latDeg)

        val minLng = lng?.minus(lngDeg)
        val maxLng = lng?.plus(lngDeg)

        return BoundingBox(
            minLat = minLat!!,
            maxLat = maxLat!!,
            minLng = minLng!!,
            maxLng = maxLng!!
        )
    }

    private fun createProfilePage(
        condition: MemberLocalCondition,
        members: List<MemberLocalResponse>,
        previousMemberCount: Int,
        localMemberIds: Set<Long>,
        seed: Long,
        hasNext: Boolean
    ): Slice<MemberLocalResponse> {

        val page = (condition.page).coerceAtLeast(1)
        val size = condition.size

        val fromIndex = (page - 1) * size - previousMemberCount
        val toIndex = (fromIndex + size).coerceAtMost(members.size)

        val pageMembers = if (fromIndex >= members.size) emptyList()
        else members.subList(fromIndex, toIndex)

        // 페이지 안에서만 섞고, 인근 회원을 서울 추가 회원보다 앞에 둔다
        val (localMembers, seoulMembers) = pageMembers.partition { it.memberId in localMemberIds }
        val pageContent = randomCustom.shuffled(seed, localMembers) + randomCustom.shuffled(seed, seoulMembers)

        return SliceImpl(pageContent, PageRequest.of(page - 1, size), hasNext)
    }

    private fun createLocalSearchKey(randomMemberId: Long, boundingBox: BoundingBox, condition: MemberLocalCondition): String {
        val conditionWithoutPage = condition.copy(page = 1)
        val search = "$randomMemberId|$boundingBox|$conditionWithoutPage"

        return DigestUtils.md5DigestAsHex(search.toByteArray())
    }

    private fun findPreviousLocalMemberIds(
        memberId: Long,
        seed: Long,
        searchKey: String,
        page: Int,
        size: Int,
        maxSize: Int
    ): List<Long> {
        if (page == 1) return emptyList()

        val previousMemberIds = redisService.getMemberLocalCursor(memberId, seed, searchKey, page)
            ?: return emptyList()

        val expectedSize = (page - 1).toLong() * size
        val isCursorUsable = previousMemberIds.size.toLong() == expectedSize && previousMemberIds.size < maxSize

        return if (isCursorUsable) previousMemberIds else emptyList()
    }

    private fun saveNextLocalCursor(
        memberId: Long,
        seed: Long,
        searchKey: String,
        nextPage: Int,
        localMemberIds: List<Long>,
        requestedSize: Int,
        randomMemberId: Long
    ) {
        val isSeoulMemberIncluded = localMemberIds.size < requestedSize
        if (isSeoulMemberIncluded || !isMemberIdOrderFromRandom(localMemberIds, randomMemberId)) return

        redisService.setMemberLocalCursor(
            memberId = memberId,
            seed = seed,
            searchKey = searchKey,
            page = nextPage,
            previousMemberIds = localMemberIds.take(requestedSize)
        )
    }

    private fun isMemberIdOrderFromRandom(memberIds: List<Long>, randomMemberId: Long): Boolean {
        val (fromRandom, beforeRandom) = memberIds.partition { it >= randomMemberId }
        return memberIds == fromRandom.sorted() + beforeRandom.sorted()
    }

    private fun createRandomMemberId(memberId: Long, seed: Long): Long {
        val cacheRandomMemberId = redisService.getMemberLocalKey(memberId, seed)
        if (isNotNull(cacheRandomMemberId)) {
            return cacheRandomMemberId!!
        }

        val findMemberMaxId = memberRepository.findMemberMaxId()
            ?: throw GlobalException(GlobalErrorCode.ENTITY_NOT_FOUND)

        val randomMemberId = randomCustom.nextLong(seed, 1, findMemberMaxId + 1)

        redisService.setMemberLocalKey(
            memberId = memberId,
            randomMemberId = randomMemberId,
            seed = seed
        )

        return randomMemberId
    }

    private fun isNotNull(value : Any?) = value != null

}
