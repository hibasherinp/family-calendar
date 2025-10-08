from rest_framework import viewsets, permissions
from .models import Family, FamilyMembership
from .serializers import FamilySerializer, FamilyMembershipSerializer
from django.shortcuts import render,redirect,get_object_or_404
from django.contrib.auth.decorators import user_passes_test ,login_required
from users.models import User
from calendars.models import Calendar, Event ,PlannerAssignment
from django.contrib import messages
from django.contrib.auth import get_user_model
from families.models import FamilyMembership
from .forms import PlannerAssignmentForm
from planner.models import PlannerResponse
from .forms import MemberProfileForm




class FamilyViewSet(viewsets.ModelViewSet):
    queryset = Family.objects.all()
    serializer_class = FamilySerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        # Automatically set the creator as the logged-in user
        serializer.save(created_by=self.request.user)


class FamilyMembershipViewSet(viewsets.ModelViewSet):
    queryset = FamilyMembership.objects.all()
    serializer_class = FamilyMembershipSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Allow users to see only their family memberships
        return FamilyMembership.objects.filter(user=self.request.user)




def families_page(request):
    return render(request, "families_list.html")

def memberships_page(request):
    return render(request, "memberships.html")

def is_admin(user):
    return user.is_authenticated and user.role == "admin"
@property
def role_in_family(self):
    return self.role


def manage_families(request):
    # Fetch all family memberships except planners
    memberships = FamilyMembership.objects.select_related('user', 'family').exclude(role='planner')
    return render(request, "families.html", {"memberships": memberships})






User = get_user_model()



User = get_user_model()

@login_required
def family_dashboard(request):
    
    membership = FamilyMembership.objects.filter(user=request.user).first()
    if not membership:
        return redirect("create_or_join_family")  

    family = membership.family

   
    calendars = Calendar.objects.filter(family=family)

    
    events = Event.objects.filter(calendar__family=family).select_related("calendar", "created_by")

   
    planners_memberships = FamilyMembership.objects.filter(
        family=family,
        role="planner"
    ).select_related("user")
    planners = [m.user for m in planners_memberships]

    
    approved_children = FamilyMembership.objects.filter(
        family=family,
        role="child",
        is_approved=True,
        is_blocked=False
    ).select_related("user", "family")

    pending_children = FamilyMembership.objects.filter(
        family=family,
        role="child",
        is_approved=False,
        is_blocked=False
    ).select_related("user", "family")

    blocked_children = FamilyMembership.objects.filter(
        family=family,
        role="child",
        is_blocked=True
    ).select_related("user", "family")

   
    for event in events:
        event.planner_responses = PlannerResponse.objects.filter(event=event)

    
    context = {
        "family": family,
        "role": membership.role,
        "calendars": calendars,
        "events": events,
        "approved_children": approved_children,
        "pending_children": pending_children,
        "blocked_children": blocked_children,
        "planners": planners,
    }

    return render(request, "family_dashboard.html", context)


@login_required
def add_member(request, family_id):
    family = get_object_or_404(Family, id=family_id)

    if request.method == "POST":
        username = request.POST.get("username")
        role = request.POST.get("role")  # 👈 parent / child / planner

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            messages.error(request, f"User '{username}' does not exist.")
            return redirect("family-dashboard")

        # Prevent duplicate membership
        membership, created = FamilyMembership.objects.get_or_create(
            user=user,
            family=family,
            defaults={"role": role}
        )

        if not created:
            messages.warning(request, f"{user.username} is already in this family.")
        else:
            messages.success(request, f"{user.username} added as {role}!")

    return redirect("family-dashboard")

@login_required
def approve_child(request, family_id, child_id):
    family = get_object_or_404(Family, id=family_id)

    membership = get_object_or_404(FamilyMembership, family=family, user=request.user)
    
    membership = FamilyMembership.objects.filter( family=family, user_id=child_id)
    if request.method=='POST':
       if membership:
            membership.is_approved = True
            print('helo')
            membership.is_blocked = False
            membership.save()
    return redirect("family-dashboard")
    

@login_required
def block_child(request, family_id, child_id):
    family = get_object_or_404(Family, id=family_id, created_by=request.user)
    membership = get_object_or_404(FamilyMembership, family=family, user_id=child_id)
    membership.is_blocked = True
    membership.save()
    return redirect("family-dashboard")


@login_required
def add_child(request, family_id):
    """Add child by username."""
    family = get_object_or_404(Family, id=family_id, created_by=request.user)

    if request.method == "POST":
        username = request.POST.get("username")
        child_user = User.objects.filter(username=username).first()

        if not child_user:
            messages.error(request, "No user found with that username.")
            return redirect("family-dashboard")

        if child_user == request.user:
            messages.error(request, "You cannot add yourself as a child.")
            return redirect("family-dashboard")

        FamilyMembership.objects.get_or_create(
            family=family,
            user=child_user,
            role_in_family="child"
        )
        messages.success(request, f"{child_user.username} added as a child.")
        return redirect("family-dashboard")

    return render(request, "add_child.html", {"family": family})


@login_required
def remove_child(request, family_id, child_id):
    """Remove a child from family."""
    family = get_object_or_404(Family, id=family_id, created_by=request.user)
    membership = get_object_or_404(
        FamilyMembership, family=family, user_id=child_id, role_in_family="child"
    )
    membership.delete()
    return redirect("family-dashboard")




def approve_member(request, member_id):
    member = get_object_or_404(User, id=member_id, role='member')
    if request.method == "POST":
        member.is_active = True
        member.save()
        messages.success(request, f"Member {member.username} approved successfully.")
        return redirect('manage_families')
    return render(request, "approve_member.html", {"member": member})

# Delete family member
def delete_member(request, member_id):

    member = get_object_or_404(User, id=member_id, role='member')
    if request.method == "POST":
        member.delete()
        messages.success(request, f"Member {member.username} deleted successfully.")
        return redirect('manage_families')
    return render(request, "delete_member.html", {"member": member})




@login_required
def assign_schedule(request):
    # Find user's family
    membership = FamilyMembership.objects.filter(user=request.user).first()
    if not membership or not membership.family:
        return redirect("family-dashboard")  # Not in a family

    family = membership.family

    if request.method == "POST":
        form = PlannerAssignmentForm(request.POST, family=family)
        if form.is_valid():
            form.save()
            return redirect("family-dashboard")
    else:
        form = PlannerAssignmentForm(family=family)

    assignments = PlannerAssignment.objects.filter(event__calendar__family=family)

    return render(request, "assign_schedule.html", {
        "form": form,
        "assignments": assignments,
    })



@login_required
def assign_to_planner(request, event_id):
    event = get_object_or_404(Event, id=event_id)

    # Make sure the user is part of the family
    membership = FamilyMembership.objects.filter(user=request.user).first()
    if not membership or event.calendar.family != membership.family:
        return redirect("family-dashboard")  # security check

    if request.method == "POST":
        planner_id = request.POST.get("planner")

        print("Planner ID from form:", planner_id)
        print("Available planners:", list(User.objects.filter(
          familymembership__family=membership.family,
          familymembership__role_in_family="planner"
           ).values("id","username")))

        # Make sure the selected planner is actually in this family
        planner = get_object_or_404(
            User,
            id=planner_id,
            familymembership__family=membership.family,
              # ✅belongs to same family
            familymembership__role_in_family="planner",  # ✅ role check
        )

        # Avoid duplicate assignments
        PlannerAssignment.objects.get_or_create(planner=planner, event=event)

    return redirect("family-dashboard")


# users/views.py


@login_required
def member_edit_profile(request):
    user = request.user

    if user.role != "member":
        messages.error(request, "Only family members can access this page.")
        return redirect("home")  # or another safe page

    if request.method == "POST":
        form = MemberProfileForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully!")
            return redirect("family-dashboard")
    else:
        form = MemberProfileForm(instance=user)

    return render(request, "family_edit_profile.html", {"form": form})
